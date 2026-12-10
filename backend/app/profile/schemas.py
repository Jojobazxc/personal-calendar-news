from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.profile.catalog import CATEGORIES
from app.profile.models import Profile
from app.profile.service import age_on, today, zodiac


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=80)
    birth_date: date
    interests: list[str] = Field(default_factory=list, max_length=len(CATEGORIES))

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("birth_date", mode="before")
    @classmethod
    def date_string(cls, value):
        if not isinstance(value, (str, date)):
            raise ValueError("Укажите дату в формате ГГГГ-ММ-ДД")
        return value

    @field_validator("birth_date")
    @classmethod
    def past_birth_date(cls, value: date) -> date:
        if value > today():
            raise ValueError("Дата рождения не может быть в будущем")
        return value

    @field_validator("interests")
    @classmethod
    def known_unique_interests(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Категории не должны повторяться")
        if set(value) - CATEGORIES.keys():
            raise ValueError("Выбрана неизвестная категория")
        return value


class ProfileResponse(BaseModel):
    name: str | None
    birth_date: date
    interests: list[str]
    age: int
    zodiac: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_profile(cls, profile: Profile) -> "ProfileResponse":
        return cls(
            name=profile.name,
            birth_date=profile.birth_date,
            interests=[category.id for category in profile.interests],
            age=age_on(profile.birth_date, today()),
            zodiac=zodiac(profile.birth_date),
            created_at=profile.created_at.replace(tzinfo=UTC),
            updated_at=profile.updated_at.replace(tzinfo=UTC),
        )
