from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.clock import CalendarDate, today
from app.core.database import get_db
from app.entertainment.dependencies import entertainment_write
from app.entertainment.schemas import (
    DayResponse,
    DiceState,
    DrawInput,
    RollInput,
    RollResponse,
    TarotState,
)
from app.entertainment.service import day_view, dice_state, draw_card, roll_dice
from app.profile.dependencies import get_current_profile
from app.profile.models import Profile

router = APIRouter(prefix="/api/v1/entertainment", tags=["entertainment"])
Database = Annotated[Session, Depends(get_db)]
CurrentProfile = Annotated[Profile, Depends(get_current_profile)]


@router.get("/day/{day}", response_model=DayResponse)
def day(day: CalendarDate, profile: CurrentProfile, db: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return day_view(db, profile, day, today())


@router.post(
    "/tarot/{day}/draw",
    response_model=TarotState,
    dependencies=[Depends(entertainment_write("tarot"))],
)
def draw(
    day: CalendarDate, payload: DrawInput, profile: CurrentProfile, db: Database, response: Response
):
    response.headers["Cache-Control"] = "no-store"
    return draw_card(db, profile.id, day, payload.position, today())


@router.get("/dice", response_model=DiceState)
def dice(profile: CurrentProfile, db: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return dice_state(db, profile.id)


@router.post(
    "/dice/roll", response_model=RollResponse, dependencies=[Depends(entertainment_write("dice"))]
)
def roll(payload: RollInput, profile: CurrentProfile, db: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return roll_dice(db, profile.id, str(payload.operation_id))
