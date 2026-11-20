from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AcademicChange, AcademicImport, Account, Note, UeSetting


def competences_published_at(db: Session, account: Account) -> datetime | None:
    """Latest accepted official value, including rows published by a partial import."""
    latest_row = db.scalar(select(func.max(UeSetting.metadata_refreshed_at)).where(
        UeSetting.account_id == account.id,
        UeSetting.metadata_source == "competences",
    ))
    dates = (latest_row, account.ue_metadata_refreshed_at)
    return max(
        (date.astimezone(UTC) if date.tzinfo else date.replace(tzinfo=UTC) for date in dates if date),
        default=None,
    )


def canonical_digest(value: object) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def record_academic_import(
    db: Session,
    *,
    account_id: str,
    recorded_at: datetime,
    sync_request_id: str | None,
    competences_status: str,
    imported_codes: set[str],
    import_id: str | None = None,
    hub_entities: dict[str, str] | None = None,
    observed_pass_keys: set[str] | None = None,
) -> str:
    """Record effective academic changes under the caller's account write lock."""
    db.flush()
    pass_entities = {
        note.source_key: canonical_digest([
            note.ue_code, note.raw_label, int(note.raw_score * 100),
            int(note.raw_coefficient * 1000), note.raw_is_resit,
        ])
        for note in db.scalars(select(Note).where(
            Note.account_id == account_id, Note.source == "pass", Note.archived.is_(False),
        ))
    }
    official_settings = list(db.scalars(select(UeSetting).where(
        UeSetting.account_id == account_id, UeSetting.metadata_source == "competences",
    )))
    competences_entities = {
        setting.code: canonical_digest([
            setting.title, setting.official_code, setting.semester, setting.source_semester,
            setting.official_grade,
            int(setting.credits_ects * 100) if setting.credits_ects is not None else None,
            int(setting.earned_credits_ects * 100) if setting.earned_credits_ects is not None else None,
            setting.metadata_refreshed_at is not None,
        ])
        for setting in official_settings
    }
    accepted = {
        setting.code: competences_entities[setting.code]
        for setting in official_settings
        if setting.code in imported_codes and setting.metadata_refreshed_at is not None
    }
    hub_entities = hub_entities or {}
    has_competences = competences_status in {"fresh", "partial", "empty"}
    accepted = {**(accepted if has_competences else {}), **hub_entities}
    competences_entities.update(hub_entities)
    batch = AcademicImport(
        id=import_id,
        account_id=account_id,
        sync_request_id=sync_request_id,
        recorded_at=recorded_at,
        pass_digest=canonical_digest(
            pass_entities if observed_pass_keys is None
            else {key: digest for key, digest in pass_entities.items() if key in observed_pass_keys}
        ),
        competences_digest=(
            canonical_digest(accepted) if has_competences or hub_entities else None
        ),
        competences_status=competences_status,
    )
    db.add(batch)
    db.flush()
    latest = (
        select(AcademicChange.source, AcademicChange.entity_key, func.max(AcademicChange.revision).label("n"))
        .where(AcademicChange.account_id == account_id)
        .group_by(AcademicChange.source, AcademicChange.entity_key)
        .subquery()
    )
    heads = {
        (change.source, change.entity_key): change
        for change in db.scalars(select(AcademicChange).join(
            latest,
            (latest.c.source == AcademicChange.source)
            & (latest.c.entity_key == AcademicChange.entity_key)
            & (latest.c.n == AcademicChange.revision),
        ).where(AcademicChange.account_id == account_id))
    }
    entities = {
        (source, key): digest
        for source, mapping in (("pass", pass_entities), ("competences", competences_entities))
        for key, digest in mapping.items()
    }
    for source, key in sorted(entities.keys() | heads.keys()):
        # HUB supplemental counts reflect observations. Omission in an import
        # does not assert that a previously observed block or outcome vanished.
        if source == "competences" and key.startswith(("bloc:", "acquis:")) and key not in hub_entities:
            continue
        head = heads.get((source, key))
        entity_digest = entities.get((source, key))
        if head is not None and head.entity_digest == entity_digest:
            continue
        revision = head.revision + 1 if head else 1
        previous_digest = head.revision_digest if head else None
        db.add(AcademicChange(
            account_id=account_id,
            source=source,
            entity_key=key,
            revision=revision,
            import_id=batch.id,
            entity_digest=entity_digest,
            previous_digest=previous_digest,
            revision_digest=canonical_digest([source, key, revision, previous_digest, entity_digest]),
        ))
    return batch.id
