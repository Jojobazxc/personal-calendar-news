from calendar import monthrange
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.clock import today
from app.core.config import get_settings
from app.core.database import get_db
from app.habits.schemas import MonthResponse
from app.habits.service import load_history, summary
from app.profile.dependencies import get_current_profile
from app.profile.models import Profile

router = APIRouter(prefix="/api/v1/calendar", tags=["calendar"])


@router.get("/today")
def current_date(_profile: Annotated[Profile, Depends(get_current_profile)], response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"today": today(), "timezone": get_settings().timezone}


@router.get("/month", response_model=MonthResponse)
def month(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[Session, Depends(get_db)],
    response: Response,
    year: Annotated[int, Query(ge=1, le=9998)],
    month: Annotated[int, Query(ge=1, le=12)],
):
    response.headers["Cache-Control"] = "no-store"
    start = date(year, month, 1)
    count = monthrange(year, month)[1]
    habits, completions = load_history(db, profile.id, start, start + timedelta(days=count - 1))
    current = today()
    return MonthResponse(
        today=current,
        timezone=get_settings().timezone,
        days=[
            summary(start + timedelta(days=offset), habits, completions, current)
            for offset in range(count)
        ],
    )
