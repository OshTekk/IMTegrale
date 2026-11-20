from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calculations import grade_for_average, grade_from_code
from app.database import utcnow
from app.limits import MAX_LEADERBOARD_PARTICIPANTS_PER_SEGMENT
from app.models import Account, LeaderboardProfile, Note, UeSetting
from app.services.academic_import import canonical_digest
from app.services.taf import (
    matches_scope,
    trend_view,
    validate_taf_code,
    validate_taf_scope,
    wishes_for_account_ids,
)
from app.taf_catalog import TAF_DISCLAIMER

LEADERBOARD_CONSENT_VERSION = "2026-07-18.4"
LEADERBOARD_RULES_VERSION = "2026-07-18.3"
LEADERBOARD_RULES_UPDATED_AT = "2026-07-18"
LEADERBOARD_WAIT = timedelta(hours=48)
LEADERBOARD_REFRESH_GRACE = timedelta(hours=72)
LEADERBOARD_HARD_STALE_AFTER = timedelta(days=30)

CAMPUSES = frozenset({"rennes", "brest", "nantes", "other"})
COHORTS = frozenset({"1a", "2a", "3a", "higher", "atypical"})
METRICS = frozenset({"gpa", "average"})


@dataclass(frozen=True, slots=True)
class LeaderboardScore:
    average: float | None
    gpa: float | None
    credits: float
    ue_count: int
    note_count: int
    missing_ects_count: int

    @property
    def eligible(self) -> bool:
        return (
            self.note_count > 0
            and self.ue_count > 0
            and self.missing_ects_count == 0
            and self.average is not None
            and self.gpa is not None
        )


def ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _has_current_consent(profile: LeaderboardProfile | None) -> bool:
    return bool(
        profile
        and profile.consent_at is not None
        and profile.consent_version == LEADERBOARD_CONSENT_VERSION
    )


def _basis_is_current(account: Account, profile: LeaderboardProfile | None) -> bool:
    metadata_at = ensure_utc(account.ue_metadata_refreshed_at)
    return bool(
        profile
        and profile.score_ects_basis
        and profile.score_basis_updated_at is not None
        and (metadata_at is None or ensure_utc(profile.score_basis_updated_at) == metadata_at)
    )


def _publication_ready(account: Account, profile: LeaderboardProfile | None) -> bool:
    if profile is None or profile.published_score_blocked:
        return False
    if profile.published_score is not None:
        segment = academic_segment(account)
        return segment is not None and profile.published_segment == segment
    return _basis_is_current(account, profile)


def _store_published_score(
    account: Account,
    profile: LeaderboardProfile,
    score: LeaderboardScore,
    ues: list[dict],
    *,
    import_id: str | None = None,
) -> None:
    profile.published_import_id = import_id
    profile.published_score = asdict(score)
    profile.published_simulation_basis_digest = canonical_digest(ues)
    profile.published_verified_at = account.last_successful_sync_at
    profile.published_segment = academic_segment(account)
    profile.published_score_blocked = False


def _clear_published_score(profile: LeaderboardProfile) -> None:
    profile.published_import_id = None
    profile.published_score = None
    profile.published_simulation_basis_digest = None
    profile.published_verified_at = None
    profile.published_segment = None
    profile.published_score_blocked = None


def normalize_official_name_part(value: str | None) -> str | None:
    normalized = unicodedata.normalize("NFKC", value or "").strip()
    normalized = re.sub(r"\s+", " ", normalized)
    if not 1 <= len(normalized) <= 120 or not any(char.isalpha() for char in normalized):
        return None
    if any(not (char.isalpha() or char in " '-.\u2019") for char in normalized):
        return None
    return normalized


def official_name(account: Account) -> str | None:
    if not account.official_first_name or not account.official_last_name:
        return None
    return f"{account.official_first_name} {account.official_last_name}"


def apply_official_identity(
    account: Account,
    *,
    first_name: str | None,
    last_name: str | None,
    detected_at: datetime | None = None,
) -> None:
    normalized_first = normalize_official_name_part(first_name)
    normalized_last = normalize_official_name_part(last_name)
    if normalized_first is not None:
        account.official_first_name = normalized_first
    if normalized_last is not None:
        account.official_last_name = normalized_last
    if account.official_first_name and account.official_last_name:
        account.official_identity_at = detected_at or utcnow()


def normalize_detected_campus(value: str | None) -> str:
    cleaned = unicodedata.normalize("NFKD", value or "")
    cleaned = "".join(char for char in cleaned if not unicodedata.combining(char)).casefold().strip()
    if not cleaned or cleaned in {"-", "inconnu", "non renseigne", "non renseigné"}:
        return "unknown"
    if "rennes" in cleaned:
        return "rennes"
    if "brest" in cleaned:
        return "brest"
    if "nantes" in cleaned:
        return "nantes"
    return "other"


def normalize_detected_program(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").strip()
    normalized = re.sub(r"\s+", " ", normalized)
    if normalized.casefold() in {"", "-", "inconnu", "non renseigné", "non renseigne"}:
        return "unknown"
    known = re.search(r"\b(FIP|FIT|FIL|FISE)\b", normalized, re.IGNORECASE)
    if known:
        return known.group(1).upper()
    if not 2 <= len(normalized) <= 32:
        return "unknown"
    if any(not (char.isalnum() or char in " -_/") for char in normalized):
        return "unknown"
    return normalized.upper()


def normalize_promotion_year(value: int | None) -> int | None:
    return value if value is not None and 2000 <= value <= 2100 else None


def academic_segment(account: Account) -> str | None:
    if account.program == "unknown" or account.promotion_year is None:
        return None
    return f"{account.program.casefold()}:{account.promotion_year}"


def _classification_review(account: Account) -> bool:
    campus_diverges = (
        account.campus_source == "admin"
        and account.detected_campus != "unknown"
        and account.campus != account.detected_campus
    )
    academic_diverges = (
        account.academic_source == "admin"
        and account.detected_program != "unknown"
        and account.detected_promotion_year is not None
        and (
            account.program != account.detected_program
            or account.promotion_year != account.detected_promotion_year
        )
    )
    return campus_diverges or academic_diverges


def apply_detected_campus(account: Account, campus: str, *, detected_at: datetime | None = None) -> None:
    normalized = campus if campus in CAMPUSES | {"unknown"} else normalize_detected_campus(campus)
    observed_at = detected_at or utcnow()
    account.detected_campus = normalized
    account.detected_campus_at = observed_at
    if account.campus_source == "admin":
        account.classification_review_required = _classification_review(account)
        return
    account.campus = normalized
    account.campus_source = "pass" if normalized != "unknown" else "unknown"
    account.campus_confirmed_at = observed_at if normalized != "unknown" else None
    account.classification_review_required = _classification_review(account)


def apply_detected_academic_profile(
    account: Account,
    *,
    program: str | None,
    promotion_year: int | None,
    detected_at: datetime | None = None,
) -> None:
    normalized_program = normalize_detected_program(program)
    normalized_year = normalize_promotion_year(promotion_year)
    observed_at = detected_at or utcnow()
    if normalized_program != "unknown":
        account.detected_program = normalized_program
    if normalized_year is not None:
        account.detected_promotion_year = normalized_year
    if account.academic_source == "admin":
        account.classification_review_required = _classification_review(account)
        return
    if normalized_program != "unknown" and normalized_year is not None:
        account.program = normalized_program
        account.promotion_year = normalized_year
        account.academic_source = "pass"
        account.academic_verified_at = observed_at
    account.classification_review_required = _classification_review(account)


def _confirm_cohort(
    account: Account,
    *,
    cohort: str,
    source: str = "owner",
) -> None:
    if cohort not in COHORTS:
        raise ValueError("Le niveau FIP doit être confirmé")
    now = utcnow()
    account.cohort = cohort
    account.cohort_confirmed_at = now
    if source == "admin":
        account.cohort_source = "admin"
        return
    account.cohort_source = "declared"


def _set_admin_campus(account: Account, campus: str) -> None:
    if campus not in CAMPUSES:
        raise ValueError("Le campus doit être renseigné")
    account.campus = campus
    account.campus_source = "admin"
    account.campus_confirmed_at = utcnow()
    account.classification_review_required = _classification_review(account)


def _set_admin_academic_profile(
    account: Account,
    *,
    program: str,
    promotion_year: int,
) -> None:
    normalized_program = normalize_detected_program(program)
    normalized_year = normalize_promotion_year(promotion_year)
    if normalized_program == "unknown" or normalized_year is None:
        raise ValueError("Le cursus et la promotion doivent être renseignés")
    account.program = normalized_program
    account.promotion_year = normalized_year
    account.academic_source = "admin"
    account.academic_verified_at = utcnow()
    account.classification_review_required = _classification_review(account)


def calculate_raw_pass_score(
    notes: list[Note],
    settings: list[UeSetting],
    *,
    ects_basis: dict[str, float] | None = None,
) -> LeaderboardScore:
    score, _ues = _calculate_raw_pass_score(notes, settings, ects_basis=ects_basis)
    return score


def _calculate_raw_pass_score(
    notes: list[Note],
    settings: list[UeSetting],
    *,
    ects_basis: dict[str, float] | None,
) -> tuple[LeaderboardScore, list[dict]]:
    grouped: dict[str, list[Note]] = defaultdict(list)
    for note in notes:
        if note.source == "pass" and not note.archived:
            grouped[note.ue_code].append(note)
    ects_by_code = (
        {code: float(value) for code, value in ects_basis.items()}
        if ects_basis is not None
        else {
            setting.code: float(setting.credits_ects)
            for setting in settings
            if setting.credits_ects is not None
        }
    )
    official_grades = {
        setting.code: grade
        for setting in settings
        if setting.metadata_source == "competences"
        and (grade := grade_from_code(setting.official_grade)) is not None
    }
    weighted_average_total = 0.0
    weighted_gpa_total = 0.0
    credits = 0.0
    missing_ects = 0
    ues = []

    for code, ue_notes in sorted(grouped.items()):
        resits = [note for note in ue_notes if note.raw_is_resit]
        if resits:
            latest = max(resits, key=lambda item: (item.updated_at, item.detected_at, item.source_key))
            average = round(float(latest.raw_score), 2)
            used_resit = True
        else:
            total = sum(note.raw_score * note.raw_coefficient for note in ue_notes)
            coefficients = sum(note.raw_coefficient for note in ue_notes)
            if coefficients <= 0:
                continue
            average = float(round(total / coefficients, 2))
            used_resit = False
        ects = ects_by_code.get(code)
        if ects is None or float(ects) <= 0:
            missing_ects += 1
            continue
        grade = official_grades.get(code) or grade_for_average(average, used_resit)
        if grade is None:
            continue
        weighted_average_total += average * float(ects)
        weighted_gpa_total += grade.gpa * float(ects)
        credits += float(ects)
        ues.append({"code": code, "average": average, "credits": float(ects)})

    average = round(weighted_average_total / credits, 2) if credits else None
    gpa = round(weighted_gpa_total / credits, 2) if credits else None
    return LeaderboardScore(
        average=average,
        gpa=gpa,
        credits=round(credits, 2),
        ue_count=len(grouped),
        note_count=sum(len(items) for items in grouped.values()),
        missing_ects_count=missing_ects,
    ), ues


def _official_ects_basis(
    db: Session,
    account: Account,
    codes: set[str] | None = None,
) -> tuple[dict[str, float], list[str]]:
    if codes is None:
        codes = set(
            db.scalars(
                select(Note.ue_code).where(
                    Note.account_id == account.id,
                    Note.source == "pass",
                    Note.archived.is_(False),
                )
            )
        )
    ordered_codes = sorted(codes)
    settings = {
        setting.code: setting
        for setting in db.scalars(
            select(UeSetting).where(
                UeSetting.account_id == account.id,
                UeSetting.code.in_(ordered_codes),
            )
        )
    }
    basis: dict[str, float] = {}
    missing: list[str] = []
    for code in ordered_codes:
        setting = settings.get(code)
        value = setting.credits_ects if setting is not None else None
        verified = bool(
            setting
            and setting.metadata_source == "competences"
            and setting.metadata_refreshed_at is not None
        )
        if not verified or value is None or not isfinite(value) or not 0 < value <= 60:
            missing.append(code)
        else:
            basis[code] = round(float(value), 2)
    return basis, missing


def _official_leaderboard_score(
    db: Session,
    account: Account,
) -> tuple[LeaderboardScore, dict[str, float], list[str], list[dict]]:
    notes = list(
        db.scalars(
            select(Note).where(
                Note.account_id == account.id,
                Note.source == "pass",
                Note.archived.is_(False),
            )
        )
    )
    settings = list(
        db.scalars(select(UeSetting).where(UeSetting.account_id == account.id))
    )
    basis, missing = _official_ects_basis(db, account, {note.ue_code for note in notes})
    score, ues = _calculate_raw_pass_score(notes, settings, ects_basis=basis)
    return score, basis, missing, ues


def account_leaderboard_score(db: Session, account_id: str) -> LeaderboardScore:
    account = db.get(Account, account_id)
    if account is None:
        raise ValueError("Compte introuvable")
    score, _basis, _missing, _ues = _official_leaderboard_score(db, account)
    return score


def preserve_legacy_publication(db: Session, account: Account) -> None:
    """Capture an eligible 0030 score before a worker changes its inputs."""
    profile = db.get(LeaderboardProfile, account.id, populate_existing=True, with_for_update=True)
    if (
        profile is None or profile.published_score is not None or profile.published_score_blocked
        or not profile.is_participating or not _has_current_consent(profile)
        or profile.suspended_at is not None or not _basis_is_current(account, profile)
    ):
        return
    score, basis, missing, ues = _official_leaderboard_score(db, account)
    if not missing and score.eligible and basis == profile.score_ects_basis:
        _store_published_score(account, profile, score, ues)


def refresh_leaderboard_score_basis(
    db: Session,
    account: Account,
    profile: LeaderboardProfile,
) -> None:
    if not profile.is_participating:
        raise ValueError("La participation au classement est inactive")
    if not _has_current_consent(profile):
        raise ValueError("Le consentement au classement doit être renouvelé")
    score, basis, missing, ues = _official_leaderboard_score(db, account)
    if not score.eligible or missing:
        raise ValueError(
            "Les ECTS officiels COMPETENCES doivent être à jour avant l'actualisation : "
            + ", ".join(missing)
        )
    now = utcnow()
    profile.score_ects_basis = basis
    profile.score_basis_updated_at = account.ue_metadata_refreshed_at or now
    profile.updated_at = now
    _store_published_score(account, profile, score, ues)


def _reset_participation_for_reconsent(
    profile: LeaderboardProfile,
    *,
    now: datetime,
) -> None:
    profile.is_participating = False
    profile.joined_at = None
    profile.ranking_visible_at = None
    profile.left_at = now
    profile.rejoin_after = None
    profile.consent_version = None
    profile.consent_at = None
    _clear_published_score(profile)
    profile.score_ects_basis = None
    profile.score_basis_updated_at = None
    profile.refresh_recommended_at = None
    profile.updated_at = now


def reconcile_participating_leaderboard_basis(
    db: Session, account: Account, *, import_id: str | None = None, complete_pass: bool = True,
) -> str:
    db.flush()
    profile = db.get(LeaderboardProfile, account.id, populate_existing=True, with_for_update=True)
    if (
        profile is None
        or not profile.is_participating
        or not _has_current_consent(profile)
        or account.is_disabled
    ):
        return "unchanged"
    score, basis, missing, ues = _official_leaderboard_score(db, account)
    if not score.eligible or missing:
        if missing:
            disputed = db.scalar(select(UeSetting.code).where(
                UeSetting.account_id == account.id,
                UeSetting.code.in_(missing),
                UeSetting.metadata_source == "competences",
                UeSetting.metadata_refreshed_at.is_(None),
            ).limit(1))
            if disputed is not None:
                profile.published_score_blocked = True
        if profile.score_basis_updated_at is None:
            return "unchanged"
        profile.score_basis_updated_at = None
        return "pending"
    if not complete_pass:
        return "unchanged"
    _store_published_score(account, profile, score, ues, import_id=import_id)
    profile.refresh_recommended_at = None
    if profile.score_ects_basis == basis and _basis_is_current(account, profile):
        return "unchanged"
    profile.score_ects_basis = basis
    profile.score_basis_updated_at = account.ue_metadata_refreshed_at or utcnow()
    return "refreshed"


def _profile_for(db: Session, account: Account) -> LeaderboardProfile | None:
    return db.get(LeaderboardProfile, account.id)


def rules_view() -> dict:
    return {
        "version": LEADERBOARD_RULES_VERSION,
        "updated_at": LEADERBOARD_RULES_UPDATED_AT,
        "wait_hours": 48,
        "withdrawal_lock_hours": 0,
        "rejoin_cooldown_hours": 0,
        "source": "Notes brutes PASS et grades officiels COMPETENCES lorsqu'ils sont disponibles",
        "weighting": (
            "Moyennes d'UE et GPA pondérés par les ECTS officiels COMPETENCES courants ; "
            "un grade absent est calculé depuis PASS"
        ),
        "segment": "Cursus de primo-inscription et année de sortie vérifiés par PASS",
        "excluded": [
            "notes manuelles",
            "données et simulations locales",
            "ECTS manuels ou issus d'une ancienne génération COMPETENCES",
        ],
        "ties": "Rang dense : un score identique reçoit le même rang",
        "freshness": (
            "La date de dernière synchronisation réussie et son état sont publics ; "
            "un profil trop ancien reste visible sans rang actif"
        ),
        "public_fields": [
            "rank",
            "official_name",
            "score",
            "verified_at",
            "freshness",
            "is_self",
        ],
    }


def leaderboard_freshness(
    account: Account,
    profile: LeaderboardProfile,
    *,
    now: datetime | None = None,
) -> tuple[str, datetime | None]:
    current = ensure_utc(now or utcnow())
    verified_at = ensure_utc(
        profile.published_verified_at
        if profile.published_score is not None
        else account.last_successful_sync_at
    )
    if verified_at is None or verified_at + LEADERBOARD_HARD_STALE_AFTER <= current:
        return "stale", verified_at
    recommended_at = ensure_utc(profile.refresh_recommended_at)
    if recommended_at is None or recommended_at <= verified_at:
        return "current", verified_at
    if recommended_at + LEADERBOARD_REFRESH_GRACE <= current:
        return "stale", verified_at
    return "recommended", verified_at


def _state_for(account: Account, profile: LeaderboardProfile | None, now: datetime) -> str:
    if profile is None:
        return "not_joined"
    if profile.suspended_at is not None:
        return "suspended"
    if profile.is_participating:
        if not _has_current_consent(profile):
            return "not_joined"
        if account.is_disabled or not _publication_ready(account, profile):
            return "pending"
        visible_at = ensure_utc(profile.ranking_visible_at)
        return "active" if visible_at is not None and visible_at <= now else "pending"
    return "not_joined"


def leaderboard_profile_state(account: Account, profile: LeaderboardProfile | None) -> str:
    return _state_for(account, profile, utcnow())


def _profile_view(account: Account, profile: LeaderboardProfile | None, score: LeaderboardScore) -> dict:
    now = utcnow()
    state = _state_for(account, profile, now)
    freshness, verified_at = leaderboard_freshness(account, profile, now=now) if profile else ("stale", None)
    missing: list[str] = []
    if account.campus not in CAMPUSES:
        missing.append("campus")
    if official_name(account) is None:
        missing.append("identity")
    if academic_segment(account) is None:
        missing.append("promotion")
    if score.note_count == 0:
        missing.append("pass_notes")
    if score.missing_ects_count:
        missing.append("ects")
    withdraw_available_at = (
        profile.joined_at if profile and profile.is_participating else None
    )
    return {
        "state": state,
        "profile": {
            "official_first_name": account.official_first_name,
            "official_last_name": account.official_last_name,
            "official_name": official_name(account),
            "official_identity_at": account.official_identity_at,
            "campus": account.campus,
            "campus_source": account.campus_source,
            "campus_confirmed_at": account.campus_confirmed_at,
            "detected_campus": account.detected_campus,
            "detected_campus_at": account.detected_campus_at,
            "cohort": account.cohort,
            "cohort_source": account.cohort_source,
            "cohort_confirmed_at": account.cohort_confirmed_at,
            "program": account.program,
            "promotion_year": account.promotion_year,
            "academic_source": account.academic_source,
            "academic_verified_at": account.academic_verified_at,
            "segment": academic_segment(account),
            "classification_review_required": account.classification_review_required,
            "joined_at": profile.joined_at if profile else None,
            "ranking_visible_at": profile.ranking_visible_at if profile else None,
            "withdraw_available_at": withdraw_available_at,
            "left_at": profile.left_at if profile else None,
            "rejoin_after": profile.rejoin_after if profile else None,
            "verification_status": profile.verification_status if profile else "standard",
            "freshness": freshness,
            "verified_at": verified_at if profile else account.last_successful_sync_at,
        },
        "eligibility": {
            "eligible": not missing,
            "missing": missing,
            "score": {
                "average": score.average,
                "gpa": score.gpa,
                "credits": score.credits,
                "ue_count": score.ue_count,
                "note_count": score.note_count,
                "missing_ects_count": score.missing_ects_count,
            },
        },
        "can_withdraw": bool(profile and profile.is_participating),
        "can_delete_data": bool(profile and profile.consent_at),
        "consent_version": LEADERBOARD_CONSENT_VERSION,
        "publication": {
            "wait_complete": bool(
                profile
                and ensure_utc(profile.ranking_visible_at)
                and ensure_utc(profile.ranking_visible_at) <= now
            ),
            "score_ready": _publication_ready(account, profile),
        },
    }


def _scores_for_profiles(
    db: Session,
    profiles: list[LeaderboardProfile],
) -> dict[str, LeaderboardScore]:
    scores = {
        profile.account_id: LeaderboardScore(**profile.published_score)
        for profile in profiles if profile.published_score is not None
    }
    legacy = [profile for profile in profiles if profile.published_score is None]
    if not legacy:
        return scores
    account_ids = [profile.account_id for profile in legacy]
    notes_by_account: dict[str, list[Note]] = defaultdict(list)
    settings_by_account: dict[str, list[UeSetting]] = defaultdict(list)
    for note in db.scalars(
        select(Note).where(
            Note.account_id.in_(account_ids),
            Note.source == "pass",
            Note.archived.is_(False),
        )
    ):
        notes_by_account[note.account_id].append(note)
    for setting in db.scalars(select(UeSetting).where(UeSetting.account_id.in_(account_ids))):
        settings_by_account[setting.account_id].append(setting)
    scores.update({
        profile.account_id: calculate_raw_pass_score(
            notes_by_account.get(profile.account_id, []),
            settings_by_account.get(profile.account_id, []),
            ects_basis={
                str(code): float(value)
                for code, value in (profile.score_ects_basis or {}).items()
            },
        )
        for profile in legacy
    })
    return scores


def board_view(
    db: Session,
    *,
    viewer: Account,
    metric: str,
    campus_filter: str,
    cohort_filter: str,
    taf_filter: str | None,
    taf_scope: str,
) -> dict:
    if metric not in METRICS:
        raise ValueError("Métrique de classement invalide")
    validate_taf_code(taf_filter)
    validate_taf_scope(taf_scope)
    now = utcnow()
    statement = select(LeaderboardProfile, Account).join(
        Account,
        Account.id == LeaderboardProfile.account_id,
    ).where(
        LeaderboardProfile.is_participating.is_(True),
        LeaderboardProfile.suspended_at.is_(None),
        LeaderboardProfile.consent_version == LEADERBOARD_CONSENT_VERSION,
        LeaderboardProfile.consent_at.is_not(None),
        LeaderboardProfile.published_score_blocked.is_not(True),
        (
            (
                LeaderboardProfile.published_score.is_not(None)
                & (LeaderboardProfile.published_segment == academic_segment(viewer))
            )
            | (
                LeaderboardProfile.published_score.is_(None)
                & LeaderboardProfile.score_ects_basis.is_not(None)
                & LeaderboardProfile.score_basis_updated_at.is_not(None)
                & (
                    Account.ue_metadata_refreshed_at.is_(None)
                    | (LeaderboardProfile.score_basis_updated_at == Account.ue_metadata_refreshed_at)
                )
            )
        ),
        Account.is_disabled.is_(False),
        Account.official_first_name.is_not(None),
        Account.official_last_name.is_not(None),
        Account.program == viewer.program,
        Account.promotion_year == viewer.promotion_year,
    )
    if campus_filter != "all":
        statement = statement.where(Account.campus == campus_filter)
    rows = list(
        db.execute(statement.limit(MAX_LEADERBOARD_PARTICIPANTS_PER_SEGMENT + 1))
    )
    if len(rows) > MAX_LEADERBOARD_PARTICIPANTS_PER_SEGMENT:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "LEADERBOARD_CAPACITY_EXCEEDED",
                "message": "Ce segment est temporairement trop volumineux pour être classé.",
            },
        )
    profiles = [profile for profile, _account in rows]
    accounts = {participant.id: participant for _profile, participant in rows}
    scores = _scores_for_profiles(db, profiles)
    preferences_by_account = wishes_for_account_ids(db, accounts)
    sortable: list[
        tuple[float, tuple[str, str], LeaderboardProfile, str, datetime | None]
    ] = []
    unranked: list[
        tuple[tuple[str, str], float, LeaderboardProfile, str, datetime | None]
    ] = []
    for profile in profiles:
        score = scores[profile.account_id]
        value = score.gpa if metric == "gpa" else score.average
        account = accounts[profile.account_id]
        name = official_name(account)
        if not score.eligible or value is None or name is None:
            continue
        sort_name = (
            unicodedata.normalize("NFKD", account.official_last_name or "").casefold(),
            unicodedata.normalize("NFKD", account.official_first_name or "").casefold(),
        )
        freshness, verified_at = leaderboard_freshness(account, profile, now=now)
        if freshness == "stale":
            unranked.append((sort_name, value, profile, freshness, verified_at))
        else:
            sortable.append((value, sort_name, profile, freshness, verified_at))
    sortable.sort(key=lambda item: (-item[0], item[1]))
    unranked.sort(key=lambda item: item[0])

    eligible_account_ids = [
        profile.account_id
        for _value, _sort_name, profile, _freshness, _verified_at in sortable
    ] + [
        profile.account_id
        for _sort_name, _value, profile, _freshness, _verified_at in unranked
    ]
    trends = trend_view(
        {
            account_id: preferences_by_account.get(account_id, [])
            for account_id in eligible_account_ids
        }
    )

    entries: list[dict] = []
    owner_rank = {
        "status": "campus_filtered" if campus_filter not in ("all", viewer.campus) else "unavailable",
        "rank": None,
    }

    def add_entry(
        *,
        profile: LeaderboardProfile,
        value: float,
        rank: int | None,
        freshness: str,
        verified_at: datetime | None,
    ) -> None:
        wishes = preferences_by_account.get(profile.account_id, [])
        hidden_by_taf = taf_filter is not None and not matches_scope(wishes, taf_filter, taf_scope)
        if profile.account_id == viewer.id:
            owner_status = "stale" if rank is None else "taf_filtered" if hidden_by_taf else "ranked"
            owner_rank.update(status=owner_status, rank=rank)
        if hidden_by_taf:
            return
        entries.append(
            {
                "rank": rank,
                "official_name": official_name(accounts[profile.account_id]),
                "score": value,
                "verified_at": verified_at,
                "freshness": freshness,
                "is_self": profile.account_id == viewer.id,
                "taf_wishes": wishes,
            }
        )

    previous_score: float | None = None
    dense_rank = 0
    for value, _sort_name, profile, freshness, verified_at in sortable:
        if previous_score is None or value != previous_score:
            dense_rank += 1
            previous_score = value
        add_entry(
            profile=profile,
            value=value,
            rank=dense_rank,
            freshness=freshness,
            verified_at=verified_at,
        )
    for _sort_name, value, profile, freshness, verified_at in unranked:
        add_entry(
            profile=profile,
            value=value,
            rank=None,
            freshness=freshness,
            verified_at=verified_at,
        )
    return {
        "metric": metric,
        "campus_filter": campus_filter,
        "cohort_filter": cohort_filter,
        "segment": academic_segment(viewer),
        "calculated_at": now,
        "participant_count": len(entries),
        "entries": entries,
        "owner_rank": owner_rank,
        "taf_filter": taf_filter,
        "taf_scope": taf_scope,
        "taf_disclaimer": TAF_DISCLAIMER,
        "taf_trends": trends,
    }


def leaderboard_view(
    db: Session,
    account: Account,
    *,
    metric: str = "gpa",
    campus_filter: str = "all",
    cohort_filter: str | None = None,
    taf_filter: str | None = None,
    taf_scope: str = "any",
) -> dict:
    profile = _profile_for(db, account)
    score, basis, _missing, ues = _official_leaderboard_score(db, account)
    result = _profile_view(account, profile, score)
    selected_cohort = "official"
    if campus_filter not in CAMPUSES | {"all"}:
        raise ValueError("Filtre de classement invalide")
    validate_taf_code(taf_filter)
    validate_taf_scope(taf_scope)
    result["rules"] = rules_view()
    result["board"] = None
    if profile is not None and result["state"] == "active" and academic_segment(account) is not None:
        board = board_view(
            db,
            viewer=account,
            metric=metric,
            campus_filter=campus_filter,
            cohort_filter=selected_cohort,
            taf_filter=taf_filter,
            taf_scope=taf_scope,
        )
        board["simulation_ues"] = None
        # Simulation requires a publication that attests its exact per-UE inputs.
        if (
            metric == "average"
            and score.eligible
            and profile.score_ects_basis == basis
            and profile.published_score == asdict(score)
            and ensure_utc(profile.published_verified_at) == ensure_utc(account.last_successful_sync_at)
            and profile.published_simulation_basis_digest == canonical_digest(ues)
        ):
            board["simulation_ues"] = ues
        result["board"] = board
    return result


def join_leaderboard(
    db: Session,
    account: Account,
    *,
    consent_version: str,
) -> None:
    # Join and synchronization use the same account → profile lock order.
    db.refresh(account, with_for_update=True)
    if consent_version != LEADERBOARD_CONSENT_VERSION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="L'information de consentement a été mise à jour. Relis-la avant de confirmer.",
        )
    if account.campus not in CAMPUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Le campus PASS est indisponible. "
                "Contacte l'administrateur avant de rejoindre le classement."
            ),
        )
    if official_name(account) is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Le prénom et le nom officiels PASS sont indisponibles. "
                "Actualise PASS ou contacte l'administrateur."
            ),
        )
    if academic_segment(account) is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Le cursus et la promotion officiels sont indisponibles. "
                "Actualise PASS ou contacte l'administrateur."
            ),
        )
    score, basis, missing, ues = _official_leaderboard_score(db, account)
    if score.note_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Au moins une note PASS est nécessaire pour rejoindre le classement",
        )
    if missing or not score.eligible:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Les ECTS officiels COMPETENCES de toutes tes UE PASS doivent être à jour "
                "avant de rejoindre le classement"
            ),
        )
    profile = db.get(LeaderboardProfile, account.id, populate_existing=True, with_for_update=True)
    if profile is None:
        profile = LeaderboardProfile(account_id=account.id)
        db.add(profile)
        db.flush()
    now = utcnow()
    if profile.suspended_at is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Participation suspendue")
    if profile.is_participating and not _has_current_consent(profile):
        _reset_participation_for_reconsent(profile, now=now)
    if profile.is_participating:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Participation déjà active")
    profile.is_participating = True
    profile.joined_at = now
    profile.ranking_visible_at = now + LEADERBOARD_WAIT
    profile.left_at = None
    profile.rejoin_after = None
    profile.consent_version = consent_version
    profile.consent_at = now
    profile.verification_status = "review" if account.classification_review_required else "standard"
    profile.score_ects_basis = basis
    profile.score_basis_updated_at = account.ue_metadata_refreshed_at or now
    profile.refresh_recommended_at = None
    profile.updated_at = now
    _store_published_score(account, profile, score, ues)


def update_leaderboard_classification(
    account: Account,
    *,
    campus: str,
    program: str,
    promotion_year: int,
) -> None:
    _set_admin_campus(account, campus)
    _set_admin_academic_profile(
        account,
        program=program,
        promotion_year=promotion_year,
    )
    profile = account.leaderboard_profile
    if profile is not None:
        profile.verification_status = (
            "review" if account.classification_review_required else "standard"
        )
        profile.updated_at = utcnow()


def leave_leaderboard(profile: LeaderboardProfile) -> None:
    now = utcnow()
    profile.is_participating = False
    _clear_published_score(profile)
    profile.ranking_visible_at = None
    profile.left_at = now
    profile.rejoin_after = None
    profile.updated_at = now


def delete_leaderboard_data(
    account: Account,
    profile: LeaderboardProfile,
) -> None:
    now = utcnow()
    profile.is_participating = False
    _clear_published_score(profile)
    profile.pseudonym = None
    profile.pseudonym_key = None
    profile.joined_at = None
    profile.ranking_visible_at = None
    profile.left_at = None
    profile.consent_version = None
    profile.consent_at = None
    if profile.suspended_at is None:
        profile.verification_status = "standard"
    profile.score_ects_basis = None
    profile.score_basis_updated_at = None
    profile.refresh_recommended_at = None
    profile.rejoin_after = None
    profile.updated_at = now
    account.classification_review_required = _classification_review(account)
