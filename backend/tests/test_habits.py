from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import get_db
from app.habits.models import HabitCompletion, HabitSchedule

HEADERS = {"Origin": "http://localhost:5173", "X-Journal-Request": "1"}
BASE = "/api/v1/habits"


@pytest.fixture
def journal(client, monkeypatch):
    clock = [date(2026, 12, 9)]  # Wednesday
    monkeypatch.setattr("app.habits.router.today", lambda: clock[0])
    monkeypatch.setattr("app.calendar.router.today", lambda: clock[0])
    assert (
        client.post(
            "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": []}
        ).status_code
        == 201
    )
    return client, clock


def create(client, days=None, title="Читать", description=None):
    response = client.post(
        BASE,
        headers=HEADERS,
        json={
            "title": title,
            "description": description,
            "weekdays": days or list(range(1, 8)),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def mark(client, habit, day, completed=True):
    return client.put(
        f"{BASE}/{habit['id']}/completions/{day}", headers=HEADERS, json={"completed": completed}
    )


def view(client, day):
    response = client.get(f"{BASE}/day/{day}")
    assert response.status_code == 200, response.text
    return response.json()


def test_daily_and_custom_progress(journal):
    client, clock = journal
    assert view(client, clock[0])["has_habits"] is False
    daily = create(client)
    create(client, [4, 6], "Витамины")
    create(client, [1, 3, 5], "Спорт")
    assert view(client, clock[0])["total"] == 2
    result = mark(client, daily, clock[0]).json()
    assert (result["completed"], result["total"], result["percent"]) == (1, 2, 50)
    assert result["state"] == "partial"
    month = client.get("/api/v1/calendar/month?year=2026&month=12").json()["days"]
    assert month[8]["percent"] == 50 and month[8]["state"] == "partial"
    assert month[7]["state"] == "empty" and month[9]["state"] == "future"
    clock[0] = date(2026, 12, 15)
    result = mark(client, daily, clock[0]).json()
    assert result["percent"] == 100 and result["state"] == "complete"


@pytest.mark.parametrize("days", [[], [0], [8], [1, 1], [True], ["1"], [1.5], list(range(1, 9))])
def test_invalid_schedule(journal, days):
    client, _ = journal
    assert (
        client.post(BASE, headers=HEADERS, json={"title": "Test", "weekdays": days}).status_code
        == 422
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "  ", "weekdays": [1]},
        {"title": "a" * 121, "weekdays": [1]},
        {"title": "A", "description": "a" * 1001, "weekdays": [1]},
    ],
)
def test_invalid_text(journal, payload):
    assert journal[0].post(BASE, headers=HEADERS, json=payload).status_code == 422


def test_version_history_and_repeated_edits(journal):
    client, clock = journal
    habit = create(client)
    assert mark(client, habit, clock[0]).status_code == 200
    for days in [[4, 6], [5, 7]]:
        response = client.put(
            f"{BASE}/{habit['id']}",
            headers=HEADERS,
            json={"title": "Книга", "description": "10 страниц", "weekdays": days},
        )
        assert response.status_code == 200, response.text
        value = response.json()
        assert value["schedule"]["weekdays"] == list(range(1, 8))
        assert value["pending_schedule"] == {"weekdays": days, "effective_from": "2026-12-10"}
    assert view(client, clock[0])["percent"] == 100
    assert view(client, "2026-12-10")["total"] == 0
    assert view(client, "2026-12-11")["state"] == "future"
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert len(db.scalars(select(HabitSchedule)).all()) == 2
    clock[0] += timedelta(days=2)
    assert view(client, "2026-12-09")["percent"] == 100
    assert view(client, "2026-12-09")["habits"][0]["title"] == "Книга"
    month = client.get("/api/v1/calendar/month?year=2026&month=12").json()["days"]
    assert month[8]["percent"] == 100 and month[9]["state"] == "empty"
    assert mark(client, habit, "2026-12-10").status_code == 409
    assert mark(client, habit, "2026-12-11").status_code == 200


def test_revert_pending_schedule(journal):
    client, _ = journal
    habit = create(client)
    for days in [[1], list(range(1, 8))]:
        result = client.put(
            f"{BASE}/{habit['id']}", headers=HEADERS, json={"title": "Читать", "weekdays": days}
        )
        assert result.status_code == 200
    assert result.json()["pending_schedule"] is None


def test_completion_rules_and_empty_states(journal):
    client, clock = journal
    habit = create(client, [4, 6])
    result = view(client, clock[0])
    assert result["has_habits"] and result["state"] == "empty" and result["percent"] is None
    for day in ["2026-12-08", "2026-12-09", "2026-12-10"]:
        assert mark(client, habit, day).status_code == 409
        assert mark(client, habit, day, False).status_code == 409
    clock[0] = date(2026, 12, 12)
    assert mark(client, habit, "2026-12-10").status_code == 200
    assert view(client, "2026-12-10")["state"] == "complete"
    assert mark(client, habit, "2026-12-10", False).status_code == 200
    assert mark(client, habit, "2026-12-10", False).json()["state"] == "none_completed"
    assert mark(client, habit, "not-a-date").status_code == 422
    assert mark(client, habit, "2026-12-10T00:00:00").status_code == 422
    assert view(client, "2026-12-10")["state"] == "none_completed"
    assert client.get(f"{BASE}/day/1796850000").status_code == 422


def test_archive_keeps_current_and_historical_progress(journal):
    client, clock = journal
    habit = create(client)
    mark(client, habit, clock[0])
    assert client.post(f"{BASE}/{habit['id']}/archive", headers=HEADERS).status_code == 204
    assert client.get(BASE).json() == []
    result = view(client, clock[0])
    assert result["percent"] == 100 and result["habits"][0]["archived"]
    assert not result["habits"][0]["can_complete"]
    assert mark(client, habit, clock[0], False).status_code == 409
    assert (
        client.put(
            f"{BASE}/{habit['id']}", headers=HEADERS, json={"title": "New", "weekdays": [1]}
        ).status_code
        == 409
    )
    clock[0] += timedelta(days=1)
    assert view(client, clock[0])["total"] == 0
    assert view(client, "2026-12-09")["percent"] == 100


def test_archive_without_mark_and_manage_unscheduled(journal):
    client, clock = journal
    habit = create(client, [4, 6])
    assert len(client.get(BASE).json()) == 1
    assert view(client, clock[0])["total"] == 0
    assert client.post(f"{BASE}/{habit['id']}/archive", headers=HEADERS).status_code == 204
    assert view(client, "2026-12-10")["total"] == 0


def test_user_isolation_and_csrf(journal):
    client, clock = journal
    habit = create(client)
    assert client.post(BASE, json={"title": "No", "weekdays": [1]}).status_code == 403
    assert (
        client.put(
            f"{BASE}/{habit['id']}/completions/{clock[0]}", json={"completed": True}
        ).status_code
        == 403
    )
    client.cookies.clear()
    assert client.get(BASE).status_code == 401
    assert client.get("/api/v1/calendar/month?year=2026&month=12").status_code == 401
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "1990-01-01", "interests": []}
    )
    assert client.get(BASE).json() == []
    assert view(client, clock[0])["habits"] == []
    assert mark(client, habit, clock[0]).status_code == 404
    assert (
        client.put(
            f"{BASE}/{habit['id']}", headers=HEADERS, json={"title": "Stolen", "weekdays": [1]}
        ).status_code
        == 404
    )
    assert client.post(f"{BASE}/{habit['id']}/archive", headers=HEADERS).status_code == 404


def test_month_leap_year_and_year_boundary(journal):
    client, clock = journal
    clock[0] = date(2024, 2, 28)
    habit = create(client)
    mark(client, habit, clock[0])
    clock[0] = date(2024, 3, 1)
    mark(client, habit, "2024-02-29")
    days = client.get("/api/v1/calendar/month?year=2024&month=2").json()["days"]
    assert len(days) == 29
    assert days[-1]["percent"] == 100 and days[0]["state"] == "empty"
    clock[0] = date(2024, 12, 31)
    client.put(f"{BASE}/{habit['id']}", headers=HEADERS, json={"title": "Book", "weekdays": [3]})
    assert client.get(BASE).json()[0]["pending_schedule"]["effective_from"] == "2025-01-01"
    assert len(client.get("/api/v1/calendar/month?year=2025&month=2").json()["days"]) == 28
    for query in ["year=2026&month=13", "year=0&month=1", "year=9999&month=1"]:
        assert client.get(f"/api/v1/calendar/month?{query}").status_code == 422


def test_month_query_count_is_bounded(journal):
    client, _ = journal
    for index in range(8):
        create(client, title=f"Habit {index}")
    db_factory = client.app.dependency_overrides[get_db]
    with next(db_factory()) as db:
        engine = db.get_bind()
    statements = []

    def observe(_conn, _cursor, statement, *_args):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", observe)
    try:
        assert client.get("/api/v1/calendar/month?year=2026&month=12").status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert len(statements) <= 5  # profile + interests + habits + schedules + completions


def test_concurrent_idempotent_completions(journal):
    client, clock = journal
    habit = create(client)
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: mark(client, habit, clock[0]), range(10)))
    assert all(response.status_code == 200 for response in responses)
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert len(db.scalars(select(HabitCompletion)).all()) == 1
    assert mark(client, habit, clock[0], False).json()["completed"] == 0


def test_archive_and_completion_are_serialized(journal):
    client, clock = journal
    habit = create(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        completion = pool.submit(mark, client, habit, clock[0])
        archive = pool.submit(client.post, f"{BASE}/{habit['id']}/archive", headers=HEADERS)
        assert archive.result().status_code == 204
        assert completion.result().status_code in (200, 409)
    result = view(client, clock[0])
    assert result["total"] == 1 and not result["habits"][0]["can_complete"]
    assert mark(client, habit, clock[0], False).status_code == 409


def test_concurrent_schedule_edits_keep_one_pending_version(journal):
    client, _ = journal
    habit = create(client)
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(
            pool.map(
                lambda day: client.put(
                    f"{BASE}/{habit['id']}",
                    headers=HEADERS,
                    json={"title": "Книга", "weekdays": [day]},
                ),
                [1, 2, 3, 4],
            )
        )
    assert all(response.status_code == 200 for response in responses)
    with next(client.app.dependency_overrides[get_db]()) as db:
        assert len(db.scalars(select(HabitSchedule)).all()) == 2


def test_rate_window_expiry_and_ip_limit_across_profiles(journal, monkeypatch):
    client, _ = journal
    now = [1000]
    monkeypatch.setattr("app.habits.dependencies.time", lambda: now[0])
    monkeypatch.setenv("HABIT_IP_RATE_LIMIT", "2")
    get_settings.cache_clear()
    create(client)
    client.cookies.clear()
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "1990-01-01", "interests": []}
    )
    create(client)
    response = client.post(BASE, headers=HEADERS, json={"title": "Third", "weekdays": [1]})
    assert response.status_code == 429 and response.headers["Retry-After"] == "60"
    now[0] += 60
    create(client)


@pytest.mark.parametrize("kind", ["profile", "ip"])
def test_write_limits(journal, monkeypatch, kind):
    client, _ = journal
    monkeypatch.setenv(f"HABIT_{kind.upper()}_RATE_LIMIT", "2")
    get_settings.cache_clear()
    create(client)
    create(client)
    response = client.post(BASE, headers=HEADERS, json={"title": "Third", "weekdays": [1]})
    assert response.status_code == 429 and 1 <= int(response.headers["Retry-After"]) <= 60


def test_database_constraints(journal):
    client, _ = journal
    habit = create(client)
    with next(client.app.dependency_overrides[get_db]()) as db:
        db.add(
            HabitSchedule(habit_id=habit["id"], effective_from=date(2026, 12, 9), weekdays_mask=1)
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(
            HabitSchedule(habit_id=habit["id"], effective_from=date(2026, 12, 10), weekdays_mask=0)
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_today_uses_configured_timezone(client, monkeypatch):
    from datetime import datetime

    from app.core import clock

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 31, 22, 30, tzinfo=__import__("datetime").UTC).astimezone(tz)

    monkeypatch.setattr(clock, "datetime", Frozen)
    monkeypatch.setenv("TIMEZONE", "Europe/Moscow")
    get_settings.cache_clear()
    assert clock.today() == date(2027, 1, 1)
