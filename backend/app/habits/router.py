from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.clock import CalendarDate, today
from app.core.database import get_db
from app.habits.dependencies import habit_write
from app.habits.models import Habit
from app.habits.schemas import CompletionInput, DayResponse, HabitInput, HabitResponse
from app.habits.service import (
    create_habit,
    day_view,
    describe,
    ensure_active,
    find_habit,
    set_completion,
    update_habit,
)
from app.profile.dependencies import get_current_profile
from app.profile.models import Profile

router = APIRouter(prefix="/api/v1/habits", tags=["habits"])
Database = Annotated[Session, Depends(get_db)]
CurrentProfile = Annotated[Profile, Depends(get_current_profile)]


@router.get("", response_model=list[HabitResponse])
def active(profile: CurrentProfile, db: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    habits = db.scalars(
        select(Habit)
        .where(Habit.profile_id == profile.id, Habit.archived_on.is_(None))
        .options(selectinload(Habit.schedules))
        .order_by(Habit.created_at, Habit.id)
    )
    return [describe(habit, today()) for habit in habits]


@router.get("/day/{day}", response_model=DayResponse)
def day(day: CalendarDate, profile: CurrentProfile, db: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return day_view(db, profile.id, day, today())


@router.post("", response_model=HabitResponse, status_code=201, dependencies=[Depends(habit_write)])
def create(payload: HabitInput, profile: CurrentProfile, db: Database):
    current = today()
    return describe(create_habit(db, profile.id, payload, current), current)


@router.put("/{habit_id}", response_model=HabitResponse, dependencies=[Depends(habit_write)])
def update(habit_id: str, payload: HabitInput, profile: CurrentProfile, db: Database):
    current = today()
    habit = find_habit(db, profile.id, habit_id)
    return describe(update_habit(db, habit, payload, current), current)


@router.post("/{habit_id}/archive", status_code=204, dependencies=[Depends(habit_write)])
def archive(habit_id: str, profile: CurrentProfile, db: Database):
    habit = find_habit(db, profile.id, habit_id)
    ensure_active(habit)
    habit.archived_on = today()
    habit.updated_at = datetime.now(UTC)
    db.commit()
    return Response(status_code=204)


@router.put(
    "/{habit_id}/completions/{day}", response_model=DayResponse, dependencies=[Depends(habit_write)]
)
def completion(
    habit_id: str,
    day: CalendarDate,
    payload: CompletionInput,
    profile: CurrentProfile,
    db: Database,
):
    current = today()
    habit = find_habit(db, profile.id, habit_id)
    set_completion(db, habit, day, payload.completed, current)
    return day_view(db, profile.id, day, current)
