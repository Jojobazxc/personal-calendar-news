from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import check_csrf, limit_profile_creation
from app.profile.dependencies import find_current_profile, get_current_profile
from app.profile.models import Category, Profile
from app.profile.schemas import ProfileInput, ProfileResponse
from app.profile.service import apply_changes

router = APIRouter(prefix="/api/v1", tags=["profile"])
Database = Annotated[Session, Depends(get_db)]
CurrentProfile = Annotated[Profile, Depends(get_current_profile)]


@router.get("/interest-categories")
def categories(db: Database) -> list[dict[str, str]]:
    return [
        {"id": item.id, "label": item.label}
        for item in db.scalars(select(Category).order_by(Category.id))
    ]


@router.get("/profile", response_model=ProfileResponse)
def current(profile: CurrentProfile, response: Response) -> ProfileResponse:
    response.headers["Cache-Control"] = "no-store"
    return ProfileResponse.from_profile(profile)


@router.post(
    "/profile",
    response_model=ProfileResponse,
    status_code=201,
    dependencies=[Depends(check_csrf), Depends(limit_profile_creation)],
)
def create(payload: ProfileInput, request: Request, response: Response, db: Database):
    if find_current_profile(request, db):
        raise HTTPException(409, "Профиль уже существует")
    profile = Profile(id=str(uuid4()), created_at=datetime.now(UTC))
    apply_changes(profile, payload, db)
    db.add(profile)
    db.commit()
    settings = get_settings()
    response.set_cookie(
        settings.cookie_name,
        profile.id,
        max_age=settings.cookie_max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return ProfileResponse.from_profile(profile)


@router.put("/profile", response_model=ProfileResponse, dependencies=[Depends(check_csrf)])
def update(payload: ProfileInput, profile: CurrentProfile, response: Response, db: Database):
    db.rollback()
    db.execute(text("BEGIN IMMEDIATE"))
    db.refresh(profile)
    if {c.id for c in profile.interests} != set(payload.interests):
        profile.recommendations_revision += 1
    apply_changes(profile, payload, db)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return ProfileResponse.from_profile(profile)


@router.post("/profile/logout", status_code=204, dependencies=[Depends(check_csrf)])
def logout() -> Response:
    # Idempotent even for an absent/expired cookie; the profile itself is retained.
    settings = get_settings()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(
        settings.cookie_name, path="/", httponly=True, secure=settings.cookie_secure, samesite="lax"
    )
    return response
