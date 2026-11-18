from __future__ import annotations

import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.api_models import (
    ApiErrorEnvelope,
    AuthenticatedSessionResponse,
    ImtLoginAcceptedResponse,
    ImtLoginResultResponse,
    OkResponse,
    PasskeyResponse,
    PassReconnectResponse,
    SessionResponse,
    WebAuthnOptionsResponse,
)
from app.config import Settings, get_settings
from app.database import get_db, utcnow
from app.learning.access import learning_session_view
from app.models import Account, PasskeyCredential, ShareToken, WebSession
from app.models_operations import DurableJob
from app.schemas import (
    ImtLoginRequest,
    ImtLoginTicketRequest,
    PasskeyAuthenticationVerify,
    PasskeyRegistrationVerify,
    PassReconnectRequest,
    TokenLoginRequest,
)
from app.security import (
    AuthContext,
    cleanup_sessions,
    clear_session_cookies,
    create_web_session,
    ensure_utc,
    get_auth_context,
    login_global_rate_limiter,
    login_rate_limiter,
    matches_token_digest,
    require_action,
    require_primary_owner,
    require_primary_owner_action,
    secure_compare,
    set_session_cookies,
    share_token_prefix,
    token_digest,
)
from app.services.events import record_event
from app.services.imt_login import (
    ImtLoginFinalizationRejected,
    capture_imt_login_authority,
)
from app.services.imt_login_jobs import (
    IMT_LOGIN_TTL_SECONDS,
    login_failure,
    queue_login,
    require_login_key,
    verify_existing_portal_login,
)
from app.services.login_rate_limits import _rate_key as _shared_rate_key
from app.services.login_rate_limits import check_login_limits, reset_password_login_limits
from app.services.pass_sessions import (
    service_session_view,
)
from app.services.passkeys import (
    PasskeyError,
    authenticate_passkey,
    authentication_options,
    passkey_view,
    register_passkey,
    registration_options,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_rate_key = _shared_rate_key
_GENERIC_IMT_LOGIN_ERROR = "Connexion IMT impossible avec ces informations."


def _session_payload(
    auth: AuthContext,
    db: Session,
    settings: Settings,
    request: Request,
) -> dict:
    return {
        "authenticated": True,
        "role": auth.role,
        "auth_method": auth.session.auth_method,
        "needs_security_setup": auth.account.security_setup_completed_at is None,
        "needs_sync_setup": auth.account.sync_setup_completed_at is None,
        "account": {
            "id": auth.account.id,
            "display_name": auth.account.display_name,
            "imt_username": auth.account.imt_username if auth.role == "owner" else None,
        },
        "learning": learning_session_view(db, auth, settings, request=request),
    }


def _check_login_limits(
    request: Request,
    kind: str,
    _target: str | None,
    settings: Settings,
) -> tuple[str, str | None]:
    reservation = check_login_limits(
        request,
        kind=kind,
        settings=settings,
        shared_password_bucket=False,
        client_limiter=login_rate_limiter,
        global_limiter=login_global_rate_limiter,
    )
    return reservation.primary_key, None


@router.get("/session", response_model=SessionResponse)
def session_status(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        auth = get_auth_context(request, db, settings)
    except HTTPException:
        return {"authenticated": False}
    return _session_payload(auth, db, settings, request)


def _login_ticket_cookie(digest: str, settings: Settings) -> str:
    prefix = "__Host-" if settings.secure_cookies else ""
    return f"{prefix}botnote_imt_{digest[:32]}"


@router.post("/login/imt", status_code=202, response_model=ImtLoginAcceptedResponse)
def login_imt(
    payload: ImtLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    key = require_login_key(request)
    if request.headers.get("origin", settings.public_origin) != settings.public_origin:
        raise HTTPException(403, "Origine interdite.")
    check_login_limits(request, kind="imt", settings=settings)
    try:
        authority = capture_imt_login_authority(
            db, imt_username=payload.username, allow_signup=settings.allow_imt_signup
        )
    except ImtLoginFinalizationRejected as exc:
        raise HTTPException(401, _GENERIC_IMT_LOGIN_ERROR) from exc

    ticket = secrets.token_urlsafe(32)
    browser_secret = secrets.token_urlsafe(32)
    digest = hashlib.sha256(ticket.encode("ascii")).hexdigest()
    queue_login(
        db,
        request=request,
        settings=settings,
        key=key,
        authority=authority,
        password=payload.password,
        digest=digest,
        browser_digest=token_digest(browser_secret, settings),
    )
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        _login_ticket_cookie(digest, settings),
        browser_secret,
        max_age=IMT_LOGIN_TTL_SECONDS,
        secure=settings.secure_cookies,
        httponly=True,
        samesite="strict",
    )
    return {"ticket": ticket, "expires_in": IMT_LOGIN_TTL_SECONDS}


@router.post(
    "/login/imt/result",
    response_model=ImtLoginResultResponse,
    responses={410: {"model": ApiErrorEnvelope, "description": "Demande expirée"}},
)
def redeem_imt_login(
    payload: ImtLoginTicketRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    headers = {"Cache-Control": "no-store"}
    if request.headers.get("origin", settings.public_origin) != settings.public_origin:
        raise HTTPException(403, "Origine interdite.", headers=headers)
    digest = hashlib.sha256(payload.ticket.encode("ascii")).hexdigest()
    cookie_name = _login_ticket_cookie(digest, settings)
    browser_secret = request.cookies.get(cookie_name, "")
    if not browser_secret:
        raise HTTPException(404, "Demande introuvable.", headers=headers)
    job = db.scalar(
        select(DurableJob)
        .where(DurableJob.kind == "imt_login", DurableJob.idempotency_key == digest)
        .with_for_update()
    )
    if job is None or not matches_token_digest(job.payload["browser_digest"], browser_secret, settings):
        raise HTTPException(404, "Demande introuvable.", headers=headers)
    if utcnow().timestamp() >= job.payload["expires_at"]:
        db.delete(job)
        db.commit()
        raise HTTPException(410, "La demande a expiré.", headers=headers)
    if job.status in {"queued", "running"}:
        return JSONResponse({"status": "pending"}, headers={**headers, "Retry-After": "1"})

    if job.status == "dead_letter":
        error_code = job.error_code or "IMT_LOGIN_WORKER_FAILED"
        client_error = job.payload.get("client_error")
        db.delete(job)
        db.commit()
        raise login_failure(error_code, client_error)

    account = db.scalar(select(Account).where(Account.id == job.payload["account_id"]).with_for_update())
    if (
        account is None
        or account.is_disabled
        or account.access_generation != job.payload["access_generation"]
    ):
        db.delete(job)
        db.commit()
        raise HTTPException(401, _GENERIC_IMT_LOGIN_ERROR, headers=headers)

    web_session, session_token, csrf_token = create_web_session(
        db,
        account=account,
        role="owner",
        auth_method="imt",
        user_agent=request.headers.get("user-agent", ""),
        settings=settings,
    )
    account.last_login_at = utcnow()
    record_event(db, account_id=account.id, kind="auth:login", actor="owner", payload={"method": "imt"})
    if utcnow().timestamp() >= job.payload["expires_at"]:
        raise HTTPException(410, "La demande a expiré.", headers=headers)
    db.delete(job)
    db.commit()
    # The learning view deliberately releases its read transaction.
    session_payload = _session_payload(
        AuthContext(account=account, session=web_session), db, settings, request
    )
    response = JSONResponse(
        AuthenticatedSessionResponse.model_validate(session_payload).model_dump(mode="json"),
        headers=headers,
    )
    set_session_cookies(response, session_token, csrf_token, settings)
    response.delete_cookie(cookie_name, secure=settings.secure_cookies, httponly=True, samesite="strict")
    reset_password_login_limits(request, kind="imt", settings=settings)
    return response


@router.post("/pass/reconnect", response_model=PassReconnectResponse)
async def reconnect_pass(
    payload: PassReconnectRequest,
    request: Request,
    auth: AuthContext = Depends(require_primary_owner_action),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    limiter = check_login_limits(request, kind="pass-reconnect", settings=settings)
    await verify_existing_portal_login(
        db, request=request, settings=settings, auth=auth,
        password=payload.password, operation="pass-reconnect",
    )
    record_event(
        db, account_id=auth.account.id, kind="pass_session:renewed", actor=auth.actor,
        payload={"beta": True},
    )
    db.commit()
    limiter.reset_after_success()
    return {"ok": True, "service_session": service_session_view(db, auth.account)}


@router.post("/login/token", response_model=AuthenticatedSessionResponse)
def login_token(
    payload: TokenLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    prefix = share_token_prefix(payload.token)
    limiter = check_login_limits(request, kind="token", settings=settings)
    if not prefix:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalide")
    share = db.scalar(select(ShareToken).where(ShareToken.prefix == prefix))
    invalid = (
        share is None
        or share.revoked_at is not None
        or (share.expires_at is not None and ensure_utc(share.expires_at) <= utcnow())
    )
    if invalid or not matches_token_digest(share.digest, payload.token, settings):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalide ou expiré")

    account = db.get(Account, share.account_id)
    if account is None or account.is_disabled or share.access_generation != account.access_generation:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Accès révoqué")
    active_digest = token_digest(payload.token, settings)
    if not secure_compare(share.digest, active_digest):
        share.digest = active_digest
    share.last_used_at = utcnow()
    cleanup_sessions(db)
    web_session, session_token, csrf_token = create_web_session(
        db,
        account=account,
        role=share.role,
        auth_method="token",
        share_token_id=share.id,
        access_generation=share.access_generation,
        user_agent=request.headers.get("user-agent", ""),
        settings=settings,
    )
    record_event(
        db,
        account_id=account.id,
        kind="auth:login",
        actor=f"token:{share.id}",
        payload={"method": "token", "name": share.name},
    )
    db.commit()
    limiter.reset_after_success()

    session_payload = _session_payload(
        AuthContext(account=account, session=web_session),
        db,
        settings,
        request,
    )
    response = JSONResponse(
        AuthenticatedSessionResponse.model_validate(session_payload).model_dump(
            mode="json",
        )
    )
    set_session_cookies(response, session_token, csrf_token, settings)
    return response


@router.post("/login/passkey/options", response_model=WebAuthnOptionsResponse)
def passkey_login_options(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    check_login_limits(request, kind="passkey", settings=settings)
    result = authentication_options(db)
    db.commit()
    return result


@router.post("/login/passkey", response_model=AuthenticatedSessionResponse)
def login_passkey(
    payload: PasskeyAuthenticationVerify,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    try:
        account, passkey = authenticate_passkey(
            db,
            challenge_id=payload.challenge_id,
            credential=payload.credential,
        )
    except PasskeyError as exc:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La passkey n'a pas pu authentifier ce compte.",
        ) from exc
    cleanup_sessions(db)
    web_session, session_token, csrf_token = create_web_session(
        db,
        account=account,
        role="owner",
        auth_method="passkey",
        access_generation=passkey.access_generation,
        user_agent=request.headers.get("user-agent", ""),
        settings=settings,
    )
    record_event(
        db,
        account_id=account.id,
        kind="auth:login",
        actor="owner",
        payload={"method": "passkey", "passkey_id": passkey.id},
    )
    db.commit()
    session_payload = _session_payload(
        AuthContext(account=account, session=web_session),
        db,
        settings,
        request,
    )
    response = JSONResponse(
        AuthenticatedSessionResponse.model_validate(session_payload).model_dump(
            mode="json",
        )
    )
    set_session_cookies(response, session_token, csrf_token, settings)
    return response


@router.get("/passkeys", response_model=list[PasskeyResponse])
def list_passkeys(
    auth: AuthContext = Depends(require_primary_owner),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list(
        db.scalars(
            select(PasskeyCredential)
            .where(PasskeyCredential.account_id == auth.account.id)
            .order_by(PasskeyCredential.created_at.desc())
        )
    )
    return [passkey_view(row) for row in rows]


@router.post("/passkeys/registration/options", response_model=WebAuthnOptionsResponse)
def passkey_registration_options(
    auth: AuthContext = Depends(require_primary_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = registration_options(
            db,
            account=auth.account,
            session_id=auth.session.id,
        )
    except PasskeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    return result


@router.post("/passkeys", response_model=PasskeyResponse)
def create_passkey(
    payload: PasskeyRegistrationVerify,
    auth: AuthContext = Depends(require_primary_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    try:
        passkey = register_passkey(
            db,
            account=auth.account,
            session_id=auth.session.id,
            challenge_id=payload.challenge_id,
            name=payload.name,
            credential=payload.credential,
        )
        passkey.access_generation = auth.session.access_generation
    except PasskeyError as exc:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    auth.account.security_setup_completed_at = utcnow()
    record_event(
        db,
        account_id=auth.account.id,
        kind="passkey:created",
        actor=auth.actor,
        payload={"passkey_id": passkey.id},
    )
    db.commit()
    return passkey_view(passkey)


@router.delete("/passkeys/{passkey_id}", response_model=OkResponse)
def delete_passkey(
    passkey_id: str,
    auth: AuthContext = Depends(require_primary_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    passkey = db.scalar(
        select(PasskeyCredential).where(
            PasskeyCredential.id == passkey_id,
            PasskeyCredential.account_id == auth.account.id,
        )
    )
    if passkey is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passkey introuvable")
    account = db.scalar(
        select(Account)
        .where(Account.id == auth.account.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compte introuvable")
    account.access_generation += 1
    generation = account.access_generation
    db.execute(
        delete(WebSession).where(
            WebSession.account_id == account.id,
            WebSession.auth_method == "passkey",
        )
    )
    db.execute(
        update(WebSession).where(WebSession.account_id == account.id).values(access_generation=generation)
    )
    db.execute(
        update(ShareToken).where(ShareToken.account_id == account.id).values(access_generation=generation)
    )
    db.execute(
        update(PasskeyCredential)
        .where(
            PasskeyCredential.account_id == account.id,
            PasskeyCredential.id != passkey.id,
        )
        .values(access_generation=generation)
    )
    db.delete(passkey)
    record_event(
        db,
        account_id=auth.account.id,
        kind="passkey:deleted",
        actor=auth.actor,
        payload={"passkey_id": passkey.id},
    )
    db.commit()
    return {"ok": True}


@router.post("/security-setup/complete", response_model=OkResponse)
def complete_security_setup(
    auth: AuthContext = Depends(require_primary_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    auth.account.security_setup_completed_at = utcnow()
    record_event(
        db,
        account_id=auth.account.id,
        kind="security_setup:completed",
        actor=auth.actor,
    )
    db.commit()
    return {"ok": True}


@router.post("/logout", response_model=OkResponse)
def logout(
    auth: AuthContext = Depends(require_action),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    db.delete(auth.session)
    db.commit()
    response = JSONResponse({"ok": True})
    clear_session_cookies(response, settings)
    return response
