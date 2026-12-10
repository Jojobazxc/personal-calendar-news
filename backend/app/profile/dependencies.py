from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.profile.models import Profile


def find_current_profile(request: Request, db: Session) -> Profile | None:
    raw = request.cookies.get(get_settings().cookie_name)
    try:
        identifier = str(UUID(raw)) if raw else None
    except ValueError:
        return None
    return db.get(Profile, identifier) if identifier else None


def get_current_profile(request: Request, db: Annotated[Session, Depends(get_db)]) -> Profile:
    profile = find_current_profile(request, db)
    if profile is None:
        raise HTTPException(401, "Профиль не найден. Настройте свой журнал.")
    return profile
