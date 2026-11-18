from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Account, LeaderboardProfile, SyncRequest, UeSetting
from app.services.events import record_event
from app.services.leaderboard import (
    _basis_is_current,
    _has_current_consent,
    _official_ects_basis,
    ensure_utc,
    reconcile_participating_leaderboard_basis,
)
from app.services.operations import EXPECTED_DATABASE_REVISION


def regularize_legacy_leaderboard_basis(db: Session, account_id: str, *, apply: bool) -> str:
    """Extend a pre-fix snapshot only with rows proven by its latest partial import."""
    if db.get_bind().dialect.name != "postgresql":
        raise ValueError("La régularisation exige PostgreSQL")
    mode = "READ WRITE" if apply else "READ ONLY"
    db.execute(text(f"SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, {mode}"))
    db.execute(text("SET LOCAL lock_timeout = '2s'"))
    db.execute(text("SET LOCAL statement_timeout = '10s'"))
    revisions = db.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
    if revisions != [EXPECTED_DATABASE_REVISION]:
        raise ValueError("Révision PostgreSQL incompatible")

    account = db.get(Account, account_id, with_for_update=apply)
    profile = db.get(LeaderboardProfile, account_id, with_for_update=apply)
    if (
        account is None
        or account.is_disabled
        or account.sync_active_request_id is not None
        or profile is None
        or not profile.is_participating
        or not _has_current_consent(profile)
        or profile.suspended_at is not None
        or not _basis_is_current(account, profile)
    ):
        return "ineligible"

    basis, missing = _official_ects_basis(db, account)
    old_basis = profile.score_ects_basis
    if missing or not basis or any(basis.get(code) != value for code, value in old_basis.items()):
        return "ineligible"
    added_codes = basis.keys() - old_basis.keys()
    if not added_codes:
        return "unchanged"

    latest = db.scalar(
        select(SyncRequest)
        .where(SyncRequest.account_id == account_id)
        .order_by(SyncRequest.accepted_at.desc(), SyncRequest.id.desc())
        .limit(1)
    )
    if (
        latest is None
        or latest.status != "succeeded"
        or latest.started_at is None
        or latest.completed_at is None
    ):
        return "ineligible"
    result = latest.result or {}
    source = result.get("competences") or {}
    if (
        result.get("leaderboard_basis") != "unchanged"
        or source.get("state") != "partial"
        or source.get("preserved") != 0
        or not isinstance(source.get("accepted"), int)
        or source["accepted"] < len(basis)
    ):
        return "ineligible"
    generation = ensure_utc(account.ue_metadata_refreshed_at)
    started = ensure_utc(latest.started_at)
    finished = ensure_utc(latest.completed_at)
    observed = list(
        db.scalars(
            select(UeSetting.metadata_refreshed_at).where(
                UeSetting.account_id == account_id, UeSetting.code.in_(added_codes)
            )
        )
    )
    if (
        generation is None
        or len(observed) != len(added_codes)
        or any(
            stamp is None or not (generation < ensure_utc(stamp) and started <= ensure_utc(stamp) <= finished)
            for stamp in observed
        )
    ):
        return "ineligible"
    if not apply:
        return "would_refresh"
    if reconcile_participating_leaderboard_basis(db, account) != "refreshed":
        raise RuntimeError("La base du classement a changé pendant la régularisation")
    record_event(
        db,
        account_id=account_id,
        kind="leaderboard:basis_refreshed",
        payload={"source": "competences", "operation": "legacy_partial_repair"},
    )
    return "refreshed"
