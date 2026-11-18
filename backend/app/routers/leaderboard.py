from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api_models import LeaderboardResponse, TafWishesResponse
from app.database import get_db
from app.models import LeaderboardProfile
from app.schemas import LeaderboardJoinRequest, TafWishReplaceRequest
from app.security import AuthContext, require_owner, require_owner_action
from app.services.events import record_event
from app.services.leaderboard import (
    delete_leaderboard_data,
    join_leaderboard,
    leaderboard_view,
    leave_leaderboard,
)
from app.services.taf import delete_wishes, own_wishes_view, replace_wishes

router = APIRouter(prefix="/api/v1/leaderboard", tags=["leaderboard"])


def _view(
    db: Session,
    auth: AuthContext,
    metric: str = "gpa",
    campus: str = "all",
    cohort: str | None = None,
    taf: str | None = None,
    taf_scope: Literal["v1", "top3", "any"] = "any",
) -> dict:
    if db.get_bind().dialect.name == "postgresql":
        # Authentication and any participation changes have already committed
        # their writes. Read visibility, notes and official grades at one MVCC snapshot.
        db.rollback()
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    try:
        return leaderboard_view(
            db,
            auth.account,
            metric=metric,
            campus_filter=campus,
            cohort_filter=cohort,
            taf_filter=taf,
            taf_scope=taf_scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.get("", response_model=LeaderboardResponse)
def get_leaderboard(
    metric: str = Query(default="gpa"),
    campus: str = Query(default="all"),
    cohort: str | None = Query(default=None),
    taf: str | None = Query(default=None, max_length=16),
    taf_scope: Literal["v1", "top3", "any"] = Query(default="any"),
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict:
    return _view(db, auth, metric, campus, cohort, taf, taf_scope)


@router.get("/taf-wishes", response_model=TafWishesResponse)
def get_taf_wishes(
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict:
    return own_wishes_view(db, auth.account)


@router.put("/taf-wishes", response_model=TafWishesResponse)
def replace_taf_wishes(
    payload: TafWishReplaceRequest,
    auth: AuthContext = Depends(require_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = replace_wishes(db, auth.account, payload.wishes)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Les vœux TAF n’ont pas pu être enregistrés de façon cohérente. Réessaie.",
        ) from exc
    return result


@router.post(
    "/participation",
    status_code=status.HTTP_201_CREATED,
    response_model=LeaderboardResponse,
)
def activate_leaderboard(
    payload: LeaderboardJoinRequest,
    auth: AuthContext = Depends(require_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    try:
        join_leaderboard(
            db,
            auth.account,
            consent_version=payload.consent_version,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    record_event(
        db,
        account_id=auth.account.id,
        kind="leaderboard:joined",
        actor=auth.actor,
        payload={"consent_version": payload.consent_version},
    )
    db.commit()
    return _view(db, auth)


def _locked_owner_profile(db: Session, auth: AuthContext) -> LeaderboardProfile | None:
    # Match the worker and join paths so an erase sees an in-flight publication.
    db.refresh(auth.account, with_for_update=True)
    return db.get(LeaderboardProfile, auth.account.id, populate_existing=True, with_for_update=True)


@router.delete("/participation", response_model=LeaderboardResponse)
def withdraw_from_leaderboard(
    auth: AuthContext = Depends(require_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    profile = _locked_owner_profile(db, auth)
    if profile is not None and profile.is_participating:
        try:
            leave_leaderboard(profile)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        record_event(
            db,
            account_id=auth.account.id,
            kind="leaderboard:left",
            actor=auth.actor,
        )
        db.commit()
    return _view(db, auth)


@router.delete("/data", response_model=LeaderboardResponse)
def erase_leaderboard_data(
    auth: AuthContext = Depends(require_owner_action),
    db: Session = Depends(get_db),
) -> dict:
    profile = _locked_owner_profile(db, auth)
    if profile is not None:
        try:
            delete_leaderboard_data(auth.account, profile)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        record_event(
            db,
            account_id=auth.account.id,
            kind="leaderboard:data_deleted",
            actor=auth.actor,
        )
    delete_wishes(db, auth.account.id)
    db.commit()
    return _view(db, auth)
