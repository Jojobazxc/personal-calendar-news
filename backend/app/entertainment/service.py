from datetime import UTC, date, datetime
from hashlib import sha256
from secrets import randbelow

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entertainment.catalog import catalog
from app.entertainment.models import DiceRoll, TarotDraw
from app.entertainment.schemas import (
    Card,
    DayResponse,
    DiceState,
    Horoscope,
    Roll,
    RollResponse,
    TarotState,
    TextItem,
)
from app.profile.models import Profile
from app.profile.service import zodiac


def stable_index(day: date, namespace: str, count: int) -> int:
    # Fixed namespace offset and day ordinal: stable across processes, adjacent days differ.
    offset = int.from_bytes(sha256(f"journal:v1:{namespace}".encode()).digest()[:8], "big")
    return (day.toordinal() + offset) % count


def layout(profile_id: str, day: date) -> list[int]:
    # Distinct hidden cards. Never include this mapping in any API response.
    return sorted(
        range(22),
        key=lambda card: sha256(
            f"journal:tarot:v1:{profile_id}:{day.isoformat()}:{card}".encode()
        ).digest(),
    )[:3]


def tarot_state(db: Session, profile_id: str, day: date, today: date) -> TarotState:
    draw = db.get(TarotDraw, (profile_id, day))
    if draw:
        item = catalog("tarot")[draw.card_id]
        return TarotState(
            status="drawn",
            can_draw=False,
            message="Карта этого дня уже выбрана. Результат сохранён и не меняется.",
            selected_position=draw.position,
            card=Card(**item, image_url=f"/api/v1/entertainment/assets/{draw.card_id:02d}.svg"),
        )
    if day < today:
        return TarotState(
            status="past",
            can_draw=False,
            message="В этот день карта не выбиралась. Вытянуть её задним числом нельзя.",
        )
    if day > today:
        return TarotState(
            status="future",
            can_draw=False,
            message="Карту можно выбрать только в день, который наступил на сервере.",
        )
    return TarotState(
        status="available",
        can_draw=True,
        message="Выберите одну из трёх карт. Сегодня можно получить только одну.",
    )


def day_view(db: Session, profile: Profile, day: date, today: date) -> DayResponse:
    affirmations = catalog("affirmations")
    index = stable_index(day, "affirmation", len(affirmations))
    sign = next(
        item for item in catalog("horoscopes") if item["name"] == zodiac(profile.birth_date)
    )
    number = stable_index(day, f"horoscope:{sign['id']}", len(sign["texts"]))
    return DayResponse(
        date=day,
        today=today,
        affirmation=TextItem(id=f"affirmation-{index + 1:03d}", text=affirmations[index]),
        horoscope=Horoscope(
            id=f"{sign['id']}-{number + 1:02d}",
            sign=sign["name"],
            sign_id=sign["id"],
            symbol=sign["symbol"],
            text=sign["texts"][number],
        ),
        tarot=tarot_state(db, profile.id, day, today),
    )


def draw_card(db: Session, profile_id: str, day: date, position: int, today: date) -> TarotState:
    # Under BEGIN IMMEDIATE: the first committed choice is final, even for another position.
    existing = db.get(TarotDraw, (profile_id, day))
    if existing is not None:
        return tarot_state(db, profile_id, day, today)
    if day != today:
        raise HTTPException(409, "Получить карту можно только за сегодняшний день.")
    db.add(
        TarotDraw(
            profile_id=profile_id,
            calendar_date=day,
            card_id=layout(profile_id, day)[position - 1],
            position=position,
            created_at=datetime.now(UTC),
        )
    )
    db.commit()
    return tarot_state(db, profile_id, day, today)


def roll_die() -> int:
    return randbelow(6) + 1


def describe_roll(roll: DiceRoll) -> Roll:
    return Roll(operation_id=roll.operation_id, result=roll.result, created_at=roll.created_at)


def latest_roll(db: Session, profile_id: str) -> DiceRoll | None:
    return db.scalar(
        select(DiceRoll)
        .where(DiceRoll.profile_id == profile_id)
        .order_by(DiceRoll.id.desc())
        .limit(1)
    )


def dice_state(db: Session, profile_id: str) -> DiceState:
    latest = latest_roll(db, profile_id)
    return DiceState(roll=describe_roll(latest) if latest else None)


def roll_dice(db: Session, profile_id: str, operation_id: str) -> RollResponse:
    existing = db.scalar(
        select(DiceRoll).where(
            DiceRoll.profile_id == profile_id, DiceRoll.operation_id == operation_id
        )
    )
    if existing is None:
        existing = DiceRoll(
            profile_id=profile_id,
            operation_id=operation_id,
            result=roll_die(),
            created_at=datetime.now(UTC),
        )
        db.add(existing)
        db.flush()
    chosen = describe_roll(existing)
    latest = latest_roll(db, profile_id)
    assert latest is not None
    response = RollResponse(roll=chosen, latest_roll=describe_roll(latest))
    db.commit()
    return response
