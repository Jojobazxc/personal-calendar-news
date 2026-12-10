from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, selectinload

from app.habits.models import Habit, HabitCompletion, HabitSchedule
from app.habits.schemas import (
    DayHabit,
    DayResponse,
    DaySummary,
    HabitInput,
    HabitResponse,
    ScheduleResponse,
)


def mask(days: list[int]) -> int:
    return sum(1 << (day - 1) for day in days)


def weekdays(value: int) -> list[int]:
    return [day for day in range(1, 8) if value & (1 << (day - 1))]


def schedule_on(habit: Habit, day: date) -> HabitSchedule | None:
    return next((s for s in reversed(habit.schedules) if s.effective_from <= day), None)


def scheduled(habit: Habit, day: date) -> bool:
    version = schedule_on(habit, day)
    return bool(
        habit.starts_on <= day
        and (habit.archived_on is None or day <= habit.archived_on)
        and version
        and version.weekdays_mask & (1 << (day.isoweekday() - 1))
    )


def find_habit(db: Session, profile_id: str, identifier: str) -> Habit:
    habit = db.scalar(
        select(Habit)
        .where(Habit.id == identifier, Habit.profile_id == profile_id)
        .options(selectinload(Habit.schedules))
        .execution_options(populate_existing=True)
    )
    if habit is None:
        raise HTTPException(404, "Привычка не найдена.")
    return habit


def ensure_active(habit: Habit) -> None:
    if habit.archived_on is not None:
        raise HTTPException(409, "Привычка в архиве. История сохранена, изменения недоступны.")


def describe(habit: Habit, today: date) -> HabitResponse:
    current = schedule_on(habit, today)
    assert current is not None
    pending = next((s for s in habit.schedules if s.effective_from > today), None)

    def version(s: HabitSchedule) -> ScheduleResponse:
        return ScheduleResponse(effective_from=s.effective_from, weekdays=weekdays(s.weekdays_mask))

    return HabitResponse(
        id=habit.id,
        title=habit.title,
        description=habit.description,
        starts_on=habit.starts_on,
        archived_on=habit.archived_on,
        created_at=habit.created_at,
        updated_at=habit.updated_at,
        schedule=version(current),
        pending_schedule=version(pending) if pending else None,
    )


def create_habit(db: Session, profile_id: str, payload: HabitInput, today: date) -> Habit:
    now = datetime.now(UTC)
    habit = Habit(
        id=str(uuid4()),
        profile_id=profile_id,
        title=payload.title,
        description=payload.description or None,
        starts_on=today,
        created_at=now,
        updated_at=now,
        schedules=[HabitSchedule(effective_from=today, weekdays_mask=mask(payload.weekdays))],
    )
    db.add(habit)
    identifier = habit.id
    db.commit()
    return find_habit(db, profile_id, identifier)


def update_habit(db: Session, habit: Habit, payload: HabitInput, today: date) -> Habit:
    ensure_active(habit)
    habit.title, habit.description = payload.title, payload.description or None
    habit.updated_at = datetime.now(UTC)
    tomorrow = today + timedelta(days=1)
    pending = next((s for s in habit.schedules if s.effective_from == tomorrow), None)
    current = schedule_on(habit, today)
    new_mask = mask(payload.weekdays)
    if current and new_mask == current.weekdays_mask:
        # Reverting to today's schedule cancels an already queued change.
        if pending:
            habit.schedules.remove(pending)
    elif pending:
        pending.weekdays_mask = new_mask
    else:
        habit.schedules.append(HabitSchedule(effective_from=tomorrow, weekdays_mask=new_mask))
    identifier, profile_id = habit.id, habit.profile_id
    db.commit()
    return find_habit(db, profile_id, identifier)


def set_completion(db: Session, habit: Habit, day: date, completed: bool, today: date) -> None:
    ensure_active(habit)
    if day > today or not scheduled(habit, day):
        raise HTTPException(
            409, "Нельзя изменить отметку: дата в будущем или вне расписания привычки."
        )
    if completed:
        db.execute(
            insert(HabitCompletion)
            .values(habit_id=habit.id, completion_date=day, created_at=datetime.now(UTC))
            .on_conflict_do_nothing(index_elements=["habit_id", "completion_date"])
        )
    else:
        record = db.get(HabitCompletion, (habit.id, day))
        if record:
            db.delete(record)
    db.commit()


def load_history(db: Session, profile_id: str, start: date, end: date):
    # Three bounded queries, independent of the number of days/habits. No lazy loads.
    habits = list(
        db.scalars(
            select(Habit)
            .where(
                Habit.profile_id == profile_id,
                Habit.starts_on <= end,
                or_(Habit.archived_on.is_(None), Habit.archived_on >= start),
            )
            .options(selectinload(Habit.schedules))
            .order_by(Habit.created_at, Habit.id)
        )
    )
    completions = set(
        db.execute(
            select(HabitCompletion.habit_id, HabitCompletion.completion_date)
            .join(Habit, Habit.id == HabitCompletion.habit_id)
            .where(
                Habit.profile_id == profile_id, HabitCompletion.completion_date.between(start, end)
            )
        ).all()
    )
    return habits, completions


def summary(day: date, habits: list[Habit], completions: set, today: date) -> DaySummary:
    planned = [habit for habit in habits if scheduled(habit, day)]
    total = len(planned)
    done = sum((habit.id, day) in completions for habit in planned)
    state = (
        "empty"
        if not total
        else "future"
        if day > today
        else "complete"
        if done == total
        else "partial"
        if done
        else "none_completed"
    )
    return DaySummary(
        date=day,
        total=total,
        completed=done,
        percent=round(done * 100 / total) if total else None,
        state=state,
        is_future=day > today,
    )


def day_view(db: Session, profile_id: str, day: date, today: date) -> DayResponse:
    habits, completions = load_history(db, profile_id, day, day)
    # has_habits includes habits created later than a viewed historical day.
    has_habits = (
        db.scalar(select(Habit.id).where(Habit.profile_id == profile_id).limit(1)) is not None
    )
    return DayResponse(
        **summary(day, habits, completions, today).model_dump(),
        today=today,
        has_habits=has_habits,
        habits=[
            DayHabit(
                id=h.id,
                title=h.title,
                description=h.description,
                weekdays=weekdays(schedule_on(h, day).weekdays_mask),
                completed=(h.id, day) in completions,
                can_complete=day <= today and h.archived_on is None,
                archived=h.archived_on is not None,
            )
            for h in habits
            if scheduled(h, day)
        ],
    )
