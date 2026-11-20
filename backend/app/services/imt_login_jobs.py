from __future__ import annotations

import asyncio
import base64
import logging
import secrets
from dataclasses import asdict
from typing import TYPE_CHECKING

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.crypto import EnvelopeKeyUnavailableError, HpkeEnvelopeError, RecipientPublicKey
from app.database import SessionLocal, utcnow
from app.models import Account, DurableJob, new_id
from app.security import AuthContext, client_identity
from app.services.auth_protection import AuthProtectionRejected
from app.services.imt import ImtAuthenticationError, ImtFetchError, ImtPassReportIncomplete, PassProfile
from app.services.imt_login import (
    ImtLoginAuthority,
    ImtLoginFinalizationRejected,
    lock_imt_login_account,
    persist_imt_login,
)
from app.services.imt_login_ticket_crypto import open_login_request, seal_login_request
from app.services.jobs import JobClaim, JobClaimLost, enqueue_job, finish_job, lock_job_claim
from app.services.pass_gateway import (
    GatewayResult,
    PassAccessRejected,
    attach_operation_account,
    perform_login_operation,
)
from app.services.pass_session_crypto import PassSessionEncryptionUnavailable, PassSessionEnvelopeMetadata
from app.services.pass_sessions import (
    PassSessionStorageUnavailable,
    service_snapshot_is_reusable,
    store_sealed_service_session,
)
from app.services.sync import apply_pass_profile

if TYPE_CHECKING:
    from app.services.sync_worker_credentials import SyncRuntimeContext

IMT_LOGIN_TTL_SECONDS = 300
_EXISTING_VERIFICATION_TTL_SECONDS = 45
_GENERIC_IMT_LOGIN_ERROR = "Connexion IMT impossible avec ces informations."
logger = logging.getLogger(__name__)


class LoginRequestExpired(RuntimeError):
    pass


class ImtLoginSessionIncomplete(PassSessionStorageUnavailable):
    code = "SYNC_CREDENTIAL_VERIFICATION_INCOMPLETE"


def require_login_key(request: Request) -> RecipientPublicKey:
    key = getattr(request.app.state, "imt_login_public_key", None)
    if not isinstance(key, RecipientPublicKey):
        raise HTTPException(
            503,
            {"code": "IMT_LOGIN_KEY_UNAVAILABLE", "message": "L'authentification IMT est indisponible."},
        )
    return key


def queue_login(
    db: Session,
    *,
    request: Request,
    settings: Settings,
    key: RecipientPublicKey,
    authority: ImtLoginAuthority,
    password: str,
    digest: str,
    browser_digest: str,
    operation: str = "imt",
) -> str:
    ttl = IMT_LOGIN_TTL_SECONDS if operation == "imt" else _EXISTING_VERIFICATION_TTL_SECONDS
    expires_at = int(utcnow().timestamp()) + ttl
    try:
        envelope = seal_login_request(
            key, digest, expires_at,
            {
                "authority": asdict(authority),
                "password": password,
                "client_identity": client_identity(request, settings),
                "operation": operation,
            },
        )
    except (HpkeEnvelopeError, UnicodeError) as exc:
        raise HTTPException(503, "L'authentification IMT est indisponible.") from exc
    job = enqueue_job(
        db,
        kind="imt_login",
        idempotency_key=digest,
        account_id=None,
        payload={
            "ticket_digest": digest,
            "browser_digest": browser_digest,
            "expires_at": expires_at,
            "envelope": envelope,
        },
        max_attempts=1,
    )
    db.commit()
    return job.id


def _read_internal_result(job_id: str) -> tuple[str, dict] | None:
    with SessionLocal() as db:
        job = db.get(DurableJob, job_id)
        if job is None or utcnow().timestamp() >= job.payload["expires_at"]:
            return "IMT_LOGIN_UNAVAILABLE", {}
        if job.status in {"queued", "running"}:
            return None
        result = (job.error_code or "succeeded", job.payload)
        db.delete(job)
        db.commit()
        return result


async def verify_existing_portal_login(
    db: Session,
    *,
    request: Request,
    settings: Settings,
    auth: AuthContext,
    password: str,
    operation: str,
) -> dict:
    authority = ImtLoginAuthority(
        account_id=auth.account.id,
        access_generation=auth.account.access_generation,
        imt_username=auth.account.imt_username,
        first_login=False,
        signup_allowed=False,
    )
    job_id = queue_login(
        db, request=request, settings=settings, key=require_login_key(request), authority=authority,
        password=password, digest=secrets.token_hex(32), browser_digest="", operation=operation,
    )
    while (result := await run_in_threadpool(_read_internal_result, job_id)) is None:
        await asyncio.sleep(0.25)
    code, data = result
    if code == "succeeded":
        db.refresh(auth.account)
        if not auth.account.is_disabled and auth.account.access_generation == authority.access_generation:
            return data
        code = (
            "SYNC_CREDENTIAL_ACCOUNT_CHANGED"
            if operation == "sync-credential-enroll" else "IMT_LOGIN_REJECTED"
        )
    raise login_failure(code, data.get("client_error"), operation=operation)


def login_failure(error_code: str, client_error: dict | None, *, operation: str = "imt") -> HTTPException:
    if client_error is not None:
        detail = client_error["detail"]
        return HTTPException(
            client_error["status_code"], detail,
            headers={"Cache-Control": "no-store", "Retry-After": str(detail["retry_after_seconds"])},
        )
    status_code = {"IMT_LOGIN_REJECTED": 401, "SYNC_CREDENTIAL_ACCOUNT_CHANGED": 409}.get(error_code, 503)
    if operation == "sync-credential-enroll":
        if error_code == "IMT_LOGIN_REJECTED":
            error_code = "SYNC_CREDENTIAL_VERIFICATION_FAILED"
        elif error_code == "IMT_LOGIN_UNAVAILABLE":
            error_code = "SYNC_CREDENTIAL_VERIFICATION_UNAVAILABLE"
    messages = {
        PassSessionStorageUnavailable.code: PassSessionStorageUnavailable.message,
        ImtPassReportIncomplete.code: ImtPassReportIncomplete.message,
    }
    return HTTPException(
        status_code,
        {"code": error_code, "message": messages.get(error_code, _GENERIC_IMT_LOGIN_ERROR)},
        headers={"Cache-Control": "no-store"},
    )


def _require_live(expires_at: int) -> None:
    if utcnow().timestamp() >= expires_at:
        raise LoginRequestExpired


def _prepare_enrollment(account: Account, gateway: GatewayResult, runtime: SyncRuntimeContext) -> dict:
    if not service_snapshot_is_reusable(gateway.session_snapshot):
        raise ImtLoginSessionIncomplete
    row_id = new_id()
    try:
        metadata = runtime.pass_session_sealer.seal(
            gateway.session_snapshot, account_id=account.id,
            imt_login=account.imt_username, service_session_id=row_id,
        )
    except PassSessionEncryptionUnavailable:
        raise PassSessionStorageUnavailable from None
    return {
        "row_id": row_id,
        "envelope": base64.b64encode(metadata.envelope).decode("ascii"),
        "version": metadata.version,
        "key_id": metadata.key_id,
        "profile": asdict(gateway.profile) if gateway.profile else None,
        "hub_attempted": gateway.hub_attempted,
        "hub_succeeded": gateway.hub_succeeded,
    }


def install_enrollment_session(db: Session, account: Account, verified: dict) -> None:
    store_sealed_service_session(
        db,
        account,
        row_id=verified["row_id"],
        metadata=PassSessionEnvelopeMetadata(
            envelope=base64.b64decode(verified["envelope"], validate=True),
            version=verified["version"],
            key_id=verified["key_id"],
        ),
        hub_attempted=verified["hub_attempted"],
        hub_succeeded=verified["hub_succeeded"],
    )
    profile = verified["profile"]
    apply_pass_profile(account, PassProfile(**profile) if profile is not None else None)
    account.student_status_verified_at = utcnow()


def _process_login(claim: JobClaim, runtime: SyncRuntimeContext | None) -> None:
    if runtime is None or runtime.imt_login_keyring is None:
        raise EnvelopeKeyUnavailableError
    if runtime.pass_session_sealer is None:
        raise PassSessionStorageUnavailable
    envelope = claim.payload
    expires_at = envelope["expires_at"]
    _require_live(expires_at)
    data = open_login_request(
        runtime.imt_login_keyring, envelope["ticket_digest"], expires_at, envelope["envelope"]
    )
    authority = ImtLoginAuthority(**data["authority"])
    operation = data["operation"]
    if operation not in {"imt", "pass-reconnect", "sync-credential-enroll"}:
        raise ValueError("Invalid IMT operation")
    gateway = perform_login_operation(
        username=authority.imt_username,
        password=data.pop("password"),
        account_id=authority.account_id,
        raw_client_identity=data["client_identity"],
        initial_import=authority.initial_import,
        **({"operation_kind": "sync-credential-enroll"} if operation == "sync-credential-enroll" else {}),
    )
    if (
        gateway.authenticated_username is None
        or gateway.profile_fetched != (gateway.profile is not None)
    ):
        raise ImtLoginFinalizationRejected

    with SessionLocal() as db:
        job = lock_job_claim(db, claim)
        _require_live(expires_at)
        try:
            locked = lock_imt_login_account(
                db,
                authority=authority,
                authenticated_username=gateway.authenticated_username,
                allow_signup=get_settings().allow_imt_signup,
            )
        except ImtLoginFinalizationRejected:
            if operation != "sync-credential-enroll":
                raise
            db.rollback()
            finish_job(claim, success=False, error_code="SYNC_CREDENTIAL_ACCOUNT_CHANGED")
            return
        account = locked.account
        verified = (
            {"enrollment": _prepare_enrollment(account, gateway, runtime)}
            if operation == "sync-credential-enroll" else {}
        )
        if operation != "sync-credential-enroll":
            persist_imt_login(
            db,
            locked_login=locked,
            entries=gateway.entries,
            profile=gateway.profile,
            competency_ues=gateway.competency_ues,
            competency_invalid_credits=(
                gateway.competency_diagnostics.invalid_credits
                if gateway.competency_diagnostics is not None else 0
            ),
            session_snapshot=gateway.session_snapshot,
            pass_session_sealer=runtime.pass_session_sealer,
            hub_attempted=gateway.hub_attempted,
            hub_succeeded=gateway.hub_succeeded,
            )
        db.flush()
        _require_live(expires_at)
        account_id = account.id
        job.payload = {
            "browser_digest": envelope["browser_digest"],
            "expires_at": expires_at,
            "account_id": account_id,
            "access_generation": account.access_generation,
            **verified,
        }
        job.status = "succeeded"
        job.completed_at = utcnow()
        job.worker_id = None
        job.lease_expires_at = None
        db.commit()
    attach_operation_account(gateway.operation_id, account_id)


def process_imt_login_job(claim: JobClaim, runtime: SyncRuntimeContext | None) -> None:
    try:
        _process_login(claim, runtime)
    except JobClaimLost:
        return
    except LoginRequestExpired:
        finish_job(claim, success=False, error_code="IMT_LOGIN_EXPIRED")
    except (ImtAuthenticationError, ImtLoginFinalizationRejected):
        finish_job(claim, success=False, error_code="IMT_LOGIN_REJECTED")
    except (AuthProtectionRejected, PassAccessRejected) as exc:
        finish_job(
            claim, success=False, error_code=exc.code,
            client_error={
                "status_code": exc.status_code if isinstance(exc, PassAccessRejected) else 429,
                "detail": exc.detail(),
            },
        )
    except EnvelopeKeyUnavailableError:
        finish_job(claim, success=False, error_code="IMT_LOGIN_KEY_UNAVAILABLE")
    except ImtPassReportIncomplete as exc:
        finish_job(claim, success=False, error_code=exc.code)
    except ImtFetchError:
        finish_job(claim, success=False, error_code="IMT_LOGIN_UNAVAILABLE")
    except PassSessionStorageUnavailable as exc:
        finish_job(claim, success=False, error_code=exc.code)
    except Exception as exc:
        logger.error("imt_login_job_failed", extra={"error_type": type(exc).__name__})
        finish_job(claim, success=False, error_code="IMT_LOGIN_WORKER_FAILED")
