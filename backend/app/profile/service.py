from __future__ import annotations

from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import today  # noqa: F401 - existing profile imports remain compatible
from app.profile.models import Category, Profile

if TYPE_CHECKING:
    from app.profile.schemas import ProfileInput


def apply_changes(profile: Profile, payload: ProfileInput, db: Session) -> None:
    profile.name = payload.name
    profile.birth_date = payload.birth_date
    profile.interests = list(db.scalars(select(Category).where(Category.id.in_(payload.interests))))
    profile.updated_at = datetime.now(UTC)


def age_on(birth: date, current: date) -> int:
    # A February 29 birthday advances on March 1 in non-leap years.
    return current.year - birth.year - ((current.month, current.day) < (birth.month, birth.day))


def zodiac(birth: date) -> str:
    boundaries = [
        (1, 20, "Водолей"),
        (2, 19, "Рыбы"),
        (3, 21, "Овен"),
        (4, 20, "Телец"),
        (5, 21, "Близнецы"),
        (6, 21, "Рак"),
        (7, 23, "Лев"),
        (8, 23, "Дева"),
        (9, 23, "Весы"),
        (10, 23, "Скорпион"),
        (11, 22, "Стрелец"),
        (12, 22, "Козерог"),
    ]
    result = "Козерог"
    for month, day, sign in boundaries:
        if (birth.month, birth.day) < (month, day):
            break
        result = sign
    return result
