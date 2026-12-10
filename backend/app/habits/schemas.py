from datetime import UTC, date, datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_serializer,
    field_validator,
)


class HabitInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    weekdays: list[StrictInt] = Field(min_length=1, max_length=7)

    @field_validator("weekdays")
    @classmethod
    def valid_weekdays(cls, value: list[int]) -> list[int]:
        if any(day < 1 or day > 7 for day in value) or len(value) != len(set(value)):
            raise ValueError("Выберите неповторяющиеся дни недели от 1 до 7.")
        return sorted(value)


class CompletionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    completed: StrictBool


class ScheduleResponse(BaseModel):
    effective_from: date
    weekdays: list[int]


class HabitResponse(BaseModel):
    id: str
    title: str
    description: str | None
    starts_on: date
    archived_on: date | None
    created_at: datetime
    updated_at: datetime
    schedule: ScheduleResponse
    pending_schedule: ScheduleResponse | None

    @field_serializer("created_at", "updated_at")
    def utc_timestamp(self, value: datetime) -> datetime:
        # SQLite DateTime discards tzinfo. Stored timestamps are always UTC.
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class DayHabit(BaseModel):
    id: str
    title: str
    description: str | None
    weekdays: list[int]
    completed: bool
    can_complete: bool
    archived: bool


class DaySummary(BaseModel):
    date: date
    total: int
    completed: int
    percent: int | None
    state: Literal["empty", "none_completed", "partial", "complete", "future"]
    is_future: bool


class DayResponse(DaySummary):
    today: date
    has_habits: bool
    habits: list[DayHabit]


class MonthResponse(BaseModel):
    today: date
    timezone: str
    days: list[DaySummary]
