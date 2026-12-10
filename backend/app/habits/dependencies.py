from time import time
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_writes
from app.core.security import check_csrf, client_ip
from app.profile.dependencies import get_current_profile
from app.profile.models import Profile


def habit_write(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    profile: Annotated[Profile, Depends(get_current_profile)],
    _csrf: Annotated[None, Depends(check_csrf)],
) -> None:
    settings = get_settings()
    limit_writes(
        db,
        operation="",
        profile_id=profile.id,
        ip=client_ip(request),
        profile_limit=settings.habit_profile_rate_limit,
        ip_limit=settings.habit_ip_rate_limit,
        window=settings.habit_rate_window_seconds,
        now=int(time()),
    )
