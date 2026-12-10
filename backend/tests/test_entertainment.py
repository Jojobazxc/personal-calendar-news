import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from unittest.mock import Mock
from uuid import uuid4
from xml.etree import ElementTree

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import get_db
from app.core.models import WriteLimit
from app.entertainment.catalog import RESOURCES, catalog
from app.entertainment.models import DiceRoll, TarotDraw
from app.entertainment.service import layout, roll_die, stable_index

BASE = "/api/v1/entertainment"
HEADERS = {"Origin": "http://localhost:5173", "X-Journal-Request": "1"}


@pytest.fixture
def journal(client, monkeypatch):
    current = [date(2026, 12, 9)]
    monkeypatch.setattr("app.entertainment.router.today", lambda: current[0])
    assert (
        client.post(
            "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-02-29", "interests": []}
        ).status_code
        == 201
    )
    return client, current


def day(client, value="2026-12-09"):
    response = client.get(f"{BASE}/day/{value}")
    assert response.status_code == 200, response.text
    return response.json()


def draw(client, value="2026-12-09", position=1):
    return client.post(f"{BASE}/tarot/{value}/draw", headers=HEADERS, json={"position": position})


def roll(client, identifier=None):
    return client.post(
        f"{BASE}/dice/roll", headers=HEADERS, json={"operation_id": identifier or str(uuid4())}
    )


def test_local_collections_and_original_assets():
    affirmations = catalog("affirmations")
    signs = catalog("horoscopes")
    cards = catalog("tarot")
    assert len(affirmations) == len(set(affirmations)) == 120
    assert len(signs) == len({sign["id"] for sign in signs}) == 12
    texts = [text for sign in signs for text in sign["texts"]]
    assert len(texts) == len(set(texts)) == 360
    assert all(len(sign["texts"]) == 30 for sign in signs)
    assert [card["id"] for card in cards] == list(range(22))
    assert len({card["name"] for card in cards}) == 22
    for card in cards:
        path = RESOURCES / "tarot" / f"{card['id']:02d}.svg"
        ElementTree.fromstring(path.read_text(encoding="utf-8"))
        assert "http" not in path.read_text(encoding="utf-8").replace(
            "http://www.w3.org/2000/svg", ""
        )


def test_stable_content_changes_with_date_but_never_writes(journal):
    client, _ = journal
    first = day(client)
    assert first == day(client)
    second = day(client, "2026-12-10")
    assert first["affirmation"] != second["affirmation"]
    assert first["horoscope"] != second["horoscope"]
    assert first["tarot"]["card"] is None and first["tarot"]["can_draw"]
    assert set(first["tarot"]) == {"status", "can_draw", "message", "card", "selected_position"}
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert db.scalars(select(TarotDraw)).all() == []
        assert db.scalars(select(DiceRoll)).all() == []


@pytest.mark.parametrize(
    "birth,sign",
    [
        ("2000-03-21", "aries"),
        ("2000-04-20", "taurus"),
        ("2000-05-21", "gemini"),
        ("2000-06-21", "cancer"),
        ("2000-07-23", "leo"),
        ("2000-08-23", "virgo"),
        ("2000-09-23", "libra"),
        ("2000-10-23", "scorpio"),
        ("2000-11-22", "sagittarius"),
        ("2000-12-22", "capricorn"),
        ("2000-01-20", "aquarius"),
        ("2000-02-19", "pisces"),
    ],
)
def test_all_signs_and_birth_date_edits(journal, birth, sign):
    client, _ = journal
    before = day(client)
    client.put("/api/v1/profile", headers=HEADERS, json={"birth_date": birth, "interests": []})
    after = day(client)
    assert after["horoscope"]["sign_id"] == sign
    assert after == day(client)
    assert before["affirmation"] == after["affirmation"]


def test_hash_seed_process_restarts_and_leap_year():
    code = (
        "from datetime import date; from app.entertainment.service import stable_index,layout; "
        "print(stable_index(date(2024,2,29),'affirmation',120), "
        "layout('fixed-profile',date(2024,2,29)))"
    )
    outputs = [
        subprocess.check_output(
            [sys.executable, "-c", code], env={**os.environ, "PYTHONHASHSEED": seed}
        )
        for seed in ["1", "31337"]
    ]
    assert outputs[0] == outputs[1]
    assert (
        stable_index(date(2024, 3, 1), "a", 120)
        == (stable_index(date(2024, 2, 29), "a", 120) + 1) % 120
    )
    assert len(set(layout("profile", date(2024, 2, 29)))) == 3


def test_choice_saved_and_repeated_different_position_returns_first(journal):
    client, current = journal
    first = draw(client, position=2)
    assert first.status_code == 200
    value = first.json()
    assert value["selected_position"] == 2 and value["status"] == "drawn"
    assert not value["can_draw"]
    assert draw(client, position=3).json() == value
    assert day(client)["tarot"] == value
    assert client.get(value["card"]["image_url"]).status_code == 200
    current[0] = date(2026, 12, 10)
    assert day(client)["tarot"] == value  # Yesterday's history.
    assert draw(client).json() == value  # Repeating the old operation cannot replace it.
    assert day(client, "2026-12-10")["tarot"]["can_draw"]
    assert draw(client, "2026-12-10").status_code == 200
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert len(db.scalars(select(TarotDraw)).all()) == 2


def test_no_past_or_future_draw_and_strict_dates(journal):
    client, _ = journal
    for value, status in [("2026-12-08", "past"), ("2026-12-10", "future")]:
        assert day(client, value)["tarot"]["status"] == status
        assert draw(client, value).status_code == 409
    for value in ["2026-02-30", "2026-12-09T00:00:00", "1796850000"]:
        assert client.get(f"{BASE}/day/{value}").status_code == 422
    for position in [0, 4, True, "1", 1.5]:
        assert draw(client, position=position).status_code == 422


def test_concurrent_different_choices_save_one(journal):
    client, _ = journal
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda p: draw(client, position=p), [1, 2, 3, 2, 1, 3]))
    assert all(response.status_code == 200 for response in responses)
    assert len({json.dumps(response.json(), sort_keys=True) for response in responses}) == 1
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert len(db.scalars(select(TarotDraw)).all()) == 1


def test_die_uses_uniform_six_sided_source(monkeypatch):
    source = Mock(side_effect=range(6))
    monkeypatch.setattr("app.entertainment.service.randbelow", source)
    assert [roll_die() for _ in range(6)] == list(range(1, 7))
    assert all(call.args == (6,) for call in source.call_args_list)


def test_dice_empty_repeat_operation_and_latest(journal, monkeypatch):
    client, _ = journal
    source = Mock(side_effect=[5, 2])
    monkeypatch.setattr("app.entertainment.service.roll_die", source)
    assert client.get(f"{BASE}/dice").json() == {"roll": None}
    operation = str(uuid4())
    first = roll(client, operation).json()
    assert first["roll"]["result"] == 5
    assert first["roll"]["created_at"].endswith("Z")
    assert roll(client, operation).json() == first
    assert source.call_count == 1
    second = roll(client).json()
    repeated = roll(client, operation).json()
    assert repeated["roll"] == first["roll"]
    assert repeated["latest_roll"] == second["roll"]
    assert client.get(f"{BASE}/dice").json()["roll"] == second["roll"]
    assert source.call_count == 2


def test_concurrent_same_dice_operation(journal, monkeypatch):
    client, _ = journal
    source = Mock(return_value=3)
    monkeypatch.setattr("app.entertainment.service.roll_die", source)
    operation = str(uuid4())
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: roll(client, operation), range(10)))
    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()["roll"]["result"] == 3 for response in responses)
    assert source.call_count == 1
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert len(db.scalars(select(DiceRoll)).all()) == 1


def test_concurrent_distinct_rolls_keep_commit_order(journal, monkeypatch):
    client, _ = journal
    monkeypatch.setattr("app.entertainment.service.roll_die", lambda: 2)
    operations = [str(uuid4()) for _ in range(8)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda identifier: roll(client, identifier), operations))
    assert all(response.status_code == 200 for response in responses)
    with next(client.app.dependency_overrides[get_db]()) as db:
        rows = db.scalars(select(DiceRoll).order_by(DiceRoll.id)).all()
        assert len(rows) == 8
        latest_id = rows[-1].operation_id
    assert client.get(f"{BASE}/dice").json()["roll"]["operation_id"] == latest_id


def test_csrf_authentication_and_profile_isolation(journal, monkeypatch):
    client, _ = journal
    monkeypatch.setattr("app.entertainment.service.roll_die", lambda: 4)
    operation = str(uuid4())
    draw(client)
    first = roll(client, operation).json()["roll"]
    assert client.post(f"{BASE}/dice/roll", json={"operation_id": operation}).status_code == 403
    assert client.post(f"{BASE}/tarot/2026-12-09/draw", json={"position": 1}).status_code == 403
    client.cookies.clear()
    for path in ["/day/2026-12-09", "/dice"]:
        assert client.get(BASE + path).status_code == 401
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "1990-01-01", "interests": []}
    )
    assert day(client)["tarot"]["card"] is None
    assert client.get(f"{BASE}/dice").json()["roll"] is None
    monkeypatch.setattr("app.entertainment.service.roll_die", lambda: 6)
    assert roll(client, operation).json()["roll"]["result"] == 6
    assert first["result"] == 4
    assert draw(client).status_code == 200


@pytest.mark.parametrize(
    "operation,scope", [(o, s) for o in ["tarot", "dice"] for s in ["profile", "ip"]]
)
def test_operation_limits_independent_and_expire(journal, monkeypatch, operation, scope):
    client, _ = journal
    now = [1000]
    monkeypatch.setattr("app.entertainment.dependencies.time", lambda: now[0])
    monkeypatch.setenv(f"{operation.upper()}_{scope.upper()}_RATE_LIMIT", "2")
    get_settings.cache_clear()
    action = draw if operation == "tarot" else roll
    for _ in range(2):
        assert action(client).status_code == 200
    response = action(client)
    assert response.status_code == 429 and response.headers["Retry-After"] == "60"
    other = roll if operation == "tarot" else draw
    assert other(client).status_code == 200
    assert (
        client.post(
            "/api/v1/habits", headers=HEADERS, json={"title": "Читать", "weekdays": [1]}
        ).status_code
        == 201
    )
    now[0] += 60
    assert action(client).status_code == 200


def test_scoped_cleanup_preserves_habit_counters(journal, monkeypatch):
    client, _ = journal
    monkeypatch.setattr("app.entertainment.dependencies.time", lambda: 1000)
    with next(client.app.dependency_overrides[get_db]()) as db:
        db.add(WriteLimit(key="profile:preserve", attempts=59, window_start=900))
        db.commit()
    assert draw(client).status_code == 200
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert db.get(WriteLimit, "profile:preserve").attempts == 59


def test_database_constraints(journal):
    client, _ = journal
    draw(client)
    with next(client.app.dependency_overrides[get_db]()) as db:
        original = db.scalar(select(TarotDraw))
        db.add(
            TarotDraw(
                profile_id=original.profile_id,
                calendar_date=date(2026, 12, 10),
                position=4,
                card_id=0,
                created_at=datetime.now(UTC),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(
            DiceRoll(
                profile_id=original.profile_id,
                operation_id=str(uuid4()),
                result=7,
                created_at=datetime.now(UTC),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_real_clock_midnight_and_new_day(client, monkeypatch):
    from app.core import clock

    hours = [20]

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 31, hours[0], 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(clock, "datetime", Frozen)
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": []}
    )
    assert day(client, "2026-12-31")["today"] == "2026-12-31"
    assert draw(client, "2026-12-31").status_code == 200
    hours[0] = 22
    assert day(client, "2027-01-01")["today"] == "2027-01-01"
    assert day(client, "2026-12-31")["tarot"]["status"] == "drawn"
    assert draw(client, "2027-01-01").status_code == 200


def test_invalid_roll_request(journal):
    client, _ = journal
    for payload in [{}, {"operation_id": "bad"}, {"operation_id": str(uuid4()), "result": 6}]:
        assert client.post(f"{BASE}/dice/roll", headers=HEADERS, json=payload).status_code == 422
