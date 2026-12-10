from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_serializer


class DrawInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: Annotated[StrictInt, Field(ge=1, le=3)]


class RollInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID


class Card(BaseModel):
    id: int
    number: int
    name: str
    interpretation: str
    image_url: str


class TarotState(BaseModel):
    status: Literal["available", "drawn", "past", "future"]
    can_draw: bool
    message: str
    card: Card | None = None
    selected_position: int | None = None


class TextItem(BaseModel):
    id: str
    text: str


class Horoscope(TextItem):
    sign: str
    sign_id: str
    symbol: str


class DayResponse(BaseModel):
    date: date
    today: date
    affirmation: TextItem
    horoscope: Horoscope
    tarot: TarotState


class Roll(BaseModel):
    operation_id: str
    result: int
    created_at: datetime

    @field_serializer("created_at")
    def utc_timestamp(self, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class DiceState(BaseModel):
    roll: Roll | None


class RollResponse(BaseModel):
    roll: Roll
    latest_roll: Roll
