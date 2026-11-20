from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.calculations import clean_text, ue_code
from app.models import AcademicChange, AcademicImport, Account, LeaderboardProfile
from app.services.academic_archive import ACADEMIC_PARSER_VERSION, open_academic_archive
from app.services.academic_import import canonical_digest, record_academic_import
from app.services.imt import (
    MAX_COMPETENCY_UES,
    MAX_EXPORT_BYTES,
    MAX_HUB_RESULTS_BYTES,
    CompetencyDiagnostics,
    CompetencyUe,
    ImtFetchError,
    PassEntry,
    parse_competency_api_payload,
    parse_pass_export,
)
from app.services.leaderboard import (
    ensure_utc,
    preserve_legacy_publication,
    reconcile_participating_leaderboard_basis,
)
from app.services.operations import EXPECTED_DATABASE_REVISION
from app.services.sync import apply_competency_import, apply_pass_entries, pass_source_key

PARSER_VERSION = ACADEMIC_PARSER_VERSION
HUB_SECTIONS = ("ues", "blocs", "acquis")
HUB_CODES = re.compile(r"[A-Z0-9][A-Z0-9._-]{0,79}")
BLOCK_STATUSES = {
    "validé": "validated",
    "non validé": "not_validated",
    "en cours de validation": "pending",
    "validé sur décision du jury": "jury_validated",
}
OUTCOME_STATUSES = {"acquis": "acquired", "non acquis": "not_acquired", "en cours": "pending"}


@dataclass(slots=True)
class HubCapture:
    sections: tuple[str, ...] = ()
    ues: list[CompetencyUe] | None = None
    diagnostics: CompetencyDiagnostics = field(default_factory=CompetencyDiagnostics)
    entities: dict[str, str] = field(default_factory=dict)
    block_refs: set[str] = field(default_factory=set)


@dataclass(slots=True)
class ReplayBatch:
    captured_at: datetime
    complete_pass: bool
    pass_entries: list[PassEntry]
    hub: HubCapture
    result: dict


def _read_fixture(path: Path, limit: int) -> bytes:
    if not path.is_file():
        raise ValueError("Le rejeu attend un fichier local ordinaire")
    with path.open("rb") as fixture:
        content = fixture.read(limit + 1)
    if len(content) > limit:
        raise ValueError("La fixture académique dépasse la taille autorisée")
    return content


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("La fixture HUB contient une clé JSON dupliquée")
    return result


def _reject_json_constant(_value: str) -> None:
    raise ValueError("La fixture HUB contient un nombre JSON non fini")


def _hub_code(value: object) -> str:
    if isinstance(value, str):
        code = value.strip().upper()
        if HUB_CODES.fullmatch(code):
            return code
    raise ValueError("La fixture HUB contient un code de bloc ou d’acquis invalide")


def _hub_entities(section: object, *, outcome: bool) -> tuple[dict[str, str], set[str]]:
    rows = section.get("data") if isinstance(section, dict) else None
    if not isinstance(rows, list) or len(rows) > MAX_COMPETENCY_UES:
        raise ValueError("La fixture HUB ne contient pas une liste de blocs ou d’acquis bornée")
    entities: dict[str, str] = {}
    refs: set[str] = set()
    statuses = OUTCOME_STATUSES if outcome else BLOCK_STATUSES
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("La fixture HUB contient un bloc ou un acquis mal formé")
        code = _hub_code(row.get("code"))
        key = f"acquis:{code}" if outcome else f"bloc:{code}"
        title = clean_text(row["nom"]) if isinstance(row.get("nom"), str) else ""
        raw_status = row.get("valide")
        status = statuses.get(clean_text(raw_status).casefold()) if isinstance(raw_status, str) else None
        if not title or len(title) > 200 or status is None:
            raise ValueError("La fixture HUB contient un intitulé ou un état de validation invalide")
        parent = _hub_code(row.get("bloc")) if outcome else None
        digest = canonical_digest([code, title, status, parent])
        if key in entities and entities[key] != digest:
            raise ValueError("La fixture HUB contient des définitions contradictoires")
        entities[key] = digest
        if parent is not None:
            refs.add(f"bloc:{parent}")
    return entities, refs


def _parse_hub(content: bytes | None) -> HubCapture:
    if content is None:
        return HubCapture()
    obj = json.loads(
        content.decode("utf-8"), object_pairs_hook=_unique_json_object, parse_constant=_reject_json_constant,
    )
    if not isinstance(obj, dict) or not obj or obj.keys() - set(HUB_SECTIONS):
        raise ValueError("La fixture HUB attend une enveloppe de captures académiques ues, blocs ou acquis")
    hub = HubCapture(sections=tuple(section for section in HUB_SECTIONS if section in obj))
    if "ues" in obj:
        try:
            hub.ues = parse_competency_api_payload(obj["ues"], diagnostics=hub.diagnostics)
        except ImtFetchError:
            if not hub.diagnostics.unverified_codes:
                raise
    for section in ("blocs", "acquis"):
        if section in obj:
            entities, refs = _hub_entities(obj[section], outcome=section == "acquis")
            hub.entities.update(entities)
            hub.block_refs.update(refs)
    return hub


def read_replay_batch(
    pass_path: Path, hub_path: Path | None, *, captured_at: str, complete_pass: bool, parser_version: str,
) -> ReplayBatch:
    return _build_replay_batch(
        _read_fixture(pass_path, MAX_EXPORT_BYTES),
        _read_fixture(hub_path, MAX_HUB_RESULTS_BYTES) if hub_path is not None else None,
        captured_at=captured_at, complete_pass=complete_pass, parser_version=parser_version,
    )


def read_archived_replay_batch(
    pass_path: Path, hub_path: Path | None, identity: Path, *, complete_pass: bool,
) -> ReplayBatch:
    exported = open_academic_archive(pass_path, identity)
    hub = open_academic_archive(hub_path, identity) if hub_path is not None else None
    origin = exported.metadata
    if origin["source"] != "pass" or (
        hub is not None and (
            hub.metadata["source"] != "hub"
            or hub.metadata["operation_id"] != origin["operation_id"]
            or hub.metadata["parser_version"] != origin["parser_version"]
            or hub.metadata["captured_at"] < origin["captured_at"]
        )
    ):
        raise ValueError("Les captures doivent appartenir à la même opération académique")
    batch = _build_replay_batch(
        exported.body.decode(origin["encoding"]).encode("utf-8"),
        b'{"ues":' + hub.body + b'}' if hub is not None else None,
        captured_at=origin["captured_at"], complete_pass=complete_pass,
        parser_version=origin["parser_version"],
    )
    batch.result["archives"] = [origin] if hub is None else [origin, hub.metadata]
    return batch


def _build_replay_batch(
    pass_content: bytes, hub_content: bytes | None, *,
    captured_at: str, complete_pass: bool, parser_version: str,
) -> ReplayBatch:
    if parser_version != PARSER_VERSION:
        raise ValueError("Version du parseur de rejeu inconnue")
    observed_at = datetime.fromisoformat(captured_at)
    if observed_at.utcoffset() is None:
        raise ValueError("L’horodatage de capture doit inclure un fuseau")
    observed_at = observed_at.astimezone(UTC)
    pass_entries = parse_pass_export(pass_content.decode("utf-8"))
    if not pass_entries:
        raise ValueError("La fixture PASS ne contient aucune note reconnue")
    hub = _parse_hub(hub_content)
    captures = {
        "pass_sha256": hashlib.sha256(pass_content).hexdigest(),
        "hub_sha256": hashlib.sha256(hub_content).hexdigest() if hub_content is not None else None,
        "parser_version": parser_version,
        "captured_at": observed_at.isoformat(),
        "complete_pass": complete_pass,
    }
    result = {
        **captures,
        "batch_digest": canonical_digest(captures),
        "pass_notes": len(pass_entries),
        "hub": {
            "sections": hub.sections,
            "counts": {
                "ues": len(hub.ues or []),
                "blocs": sum(key.startswith("bloc:") for key in hub.entities),
                "acquis": sum(key.startswith("acquis:") for key in hub.entities),
            },
            "unverified_codes": sorted(hub.diagnostics.unverified_codes),
            "invalid_credits": hub.diagnostics.invalid_credits,
            "missing_semester": hub.diagnostics.missing_semester,
            "excluded_status": hub.diagnostics.excluded_status,
        },
    }
    return ReplayBatch(observed_at, complete_pass, pass_entries, hub, result)


def validate_replay_database(db: Session, environment: str) -> None:
    bind = db.get_bind()
    url = bind.url
    host = url.query.get("host")
    port = url.query.get("port", "5432")
    if (
        environment != "test" or url.drivername != "postgresql+psycopg"
        or not (url.database or "").endswith("_test") or url.host is not None or url.port is not None
        or url.query.keys() - {"host", "port"} or not isinstance(host, str) or not Path(host).is_absolute()
        or "," in host or not isinstance(port, str) or not re.fullmatch(r"[0-9]{1,5}", port)
        or any(os.environ.get(key) for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGPORT"))
    ):
        raise ValueError("Le rejeu exige un PostgreSQL de test isolé sur socket Unix explicite")
    directory = Path(host)
    if directory.stat().st_mode & 0o077 or not stat.S_ISSOCK((directory / f".s.PGSQL.{port}").stat().st_mode):
        raise ValueError("Le rejeu exige un répertoire de socket privé")
    if not db.scalar(text(
        "SELECT current_database() = :name AND inet_server_addr() IS NULL "
        "AND current_setting('listen_addresses') = ''"
    ).bindparams(name=url.database)):
        raise ValueError("L’instance PostgreSQL du rejeu doit être joignable uniquement sur socket Unix")
    if db.scalar(text("SELECT version_num FROM alembic_version")) != EXPECTED_DATABASE_REVISION:
        raise ValueError(f"Le rejeu exige le schéma {EXPECTED_DATABASE_REVISION}")


def _score_view(profile: LeaderboardProfile | None) -> dict | None:
    if profile is None or profile.published_score is None:
        return None
    verified_at = ensure_utc(profile.published_verified_at)
    return {
        **profile.published_score,
        "verified_at": verified_at.isoformat() if verified_at else None,
        "segment": profile.published_segment,
        "blocked": bool(profile.published_score_blocked),
    }


def _validate_outcome_parents(db: Session, account_id: str, hub: HubCapture) -> None:
    missing = hub.block_refs - hub.entities.keys()
    if not missing:
        return
    known = set(db.scalars(
        select(AcademicChange.entity_key).where(
            AcademicChange.account_id == account_id, AcademicChange.source == "competences",
            AcademicChange.entity_key.in_(missing), AcademicChange.entity_digest.is_not(None),
        )
    ))
    if missing - known:
        raise ValueError("La fixture HUB contient un acquis rattaché à un bloc inconnu")


def replay_academic_batch(
    db: Session, *, account_id: str, batch: ReplayBatch, environment: str,
) -> dict:
    """Plan or apply a synthetic replay inside the caller's transaction."""
    validate_replay_database(db, environment)
    account = db.get(Account, account_id, populate_existing=True, with_for_update=True)
    if (
        account is None or account.is_disabled
        or not account.imt_username.casefold().endswith("@example.test")
    ):
        raise ValueError("Le rejeu applique les fixtures à un compte synthétique actif @example.test")
    batch_key = f"botnote:academic-replay:{account.id}:{batch.result['batch_digest']}"
    import_id = str(uuid5(NAMESPACE_URL, batch_key))
    profile = db.get(LeaderboardProfile, account.id, populate_existing=True, with_for_update=True)
    before = _score_view(profile)
    existing = db.get(AcademicImport, import_id)
    if existing is not None:
        return {"result": batch.result, "diff": {
            "already_imported": True,
            "competences_status": existing.competences_status,
            "changes": [],
            "score": {"before": before, "after": before},
        }}

    _validate_outcome_parents(db, account.id, batch.hub)
    last_sync = ensure_utc(account.last_successful_sync_at)
    if last_sync is not None and batch.captured_at <= last_sync:
        raise ValueError("Le lot doit être postérieur au dernier import PASS du compte")
    preserve_legacy_publication(db, account)
    apply_pass_entries(
        db, account, batch.pass_entries, actor=None,
        observed_at=batch.captured_at, archive_missing=batch.complete_pass,
    )
    _, competency_state = apply_competency_import(
        db, account, batch.hub.ues, batch.hub.diagnostics,
        hub_attempted="ues" in batch.hub.sections, actor=None, observed_at=batch.captured_at,
    )
    if competency_state == "cached" and batch.hub.sections:
        competency_state = "partial"
    record_academic_import(
        db, account_id=account.id, recorded_at=batch.captured_at,
        sync_request_id=None, competences_status=competency_state,
        imported_codes={ue_code(entry.ue_code) for entry in batch.hub.ues or []},
        import_id=import_id, hub_entities=batch.hub.entities,
        observed_pass_keys={pass_source_key(entry) for entry in batch.pass_entries},
    )
    reconcile_participating_leaderboard_basis(
        db, account, import_id=import_id, complete_pass=batch.complete_pass,
    )
    db.flush()
    changes = db.execute(select(
        AcademicChange.source, AcademicChange.entity_key, AcademicChange.revision,
        AcademicChange.previous_digest, AcademicChange.entity_digest, AcademicChange.revision_digest,
    ).where(
        AcademicChange.import_id == import_id,
    ).order_by(AcademicChange.source, AcademicChange.entity_key)).mappings()
    return {"result": batch.result, "diff": {
        "already_imported": False,
        "competences_status": competency_state,
        "changes": [dict(change) for change in changes],
        "score": {"before": before, "after": _score_view(db.get(LeaderboardProfile, account_id))},
    }}
