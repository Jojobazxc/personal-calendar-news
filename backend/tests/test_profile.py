from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import client_ip
from app.profile.models import ProfileInterest
from app.profile.service import age_on, zodiac

HEADERS = {"Origin": "http://localhost:5173", "X-Journal-Request": "1"}
PAYLOAD = {"name": " Анна ", "birth_date": "2000-02-29", "interests": ["science", "culture"]}


def create(client, payload=None):
    return client.post("/api/v1/profile", json=payload or PAYLOAD, headers=HEADERS)


@pytest.mark.parametrize(
    ("birth", "today", "expected"),
    [
        (date(2000, 6, 15), date(2026, 6, 14), 25),
        (date(2000, 6, 15), date(2026, 6, 15), 26),
        (date(2000, 6, 15), date(2026, 6, 16), 26),
        (date(2000, 2, 29), date(2025, 2, 28), 24),
        (date(2000, 2, 29), date(2025, 3, 1), 25),
        (date(2000, 2, 29), date(2024, 2, 29), 24),
        (date(2026, 12, 9), date(2026, 12, 9), 0),
    ],
)
def test_age(birth, today, expected):
    assert age_on(birth, today) == expected


@pytest.mark.parametrize(
    ("month", "day", "before", "after"),
    [
        (1, 20, "Козерог", "Водолей"),
        (2, 19, "Водолей", "Рыбы"),
        (3, 21, "Рыбы", "Овен"),
        (4, 20, "Овен", "Телец"),
        (5, 21, "Телец", "Близнецы"),
        (6, 21, "Близнецы", "Рак"),
        (7, 23, "Рак", "Лев"),
        (8, 23, "Лев", "Дева"),
        (9, 23, "Дева", "Весы"),
        (10, 23, "Весы", "Скорпион"),
        (11, 22, "Скорпион", "Стрелец"),
        (12, 22, "Стрелец", "Козерог"),
    ],
)
def test_zodiac_boundaries(month, day, before, after):
    assert zodiac(date(2000, month, day - 1)) == before
    assert zodiac(date(2000, month, day)) == after


def test_cookie_restore_edit_and_isolation(client):
    assert client.get("/api/v1/profile").status_code == 401
    response = create(client)
    assert response.status_code == 201
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Max-Age=31536000" in cookie and "SameSite=lax" in cookie
    assert "Secure" not in cookie
    data = response.json()
    assert data["name"] == "Анна" and data["zodiac"] == "Рыбы"
    assert "id" not in data
    assert client.get("/api/v1/profile").json() == data
    with TestClient(client.app) as other:
        assert other.get("/api/v1/profile").status_code == 401
        assert other.put("/api/v1/profile", json=PAYLOAD, headers=HEADERS).status_code == 401
        assert create(other, {**PAYLOAD, "name": "Борис"}).status_code == 201
        assert other.get("/api/v1/profile").json()["name"] == "Борис"
        changed = client.put(
            "/api/v1/profile",
            json={"name": "Аня", "birth_date": "1995-12-22", "interests": ["travel"]},
            headers=HEADERS,
        )
        assert changed.status_code == 200
        assert changed.json()["zodiac"] == "Козерог"
        assert changed.json()["created_at"] == data["created_at"]
        assert changed.json()["updated_at"] >= data["updated_at"]
        assert other.get("/api/v1/profile").json()["name"] == "Борис"
    with TestClient(client.app) as reopened:
        reopened.cookies.update(client.cookies)
        assert reopened.get("/api/v1/profile").json()["interests"] == ["travel"]
    assert create(client).status_code == 409


@pytest.mark.parametrize("value", ["garbage", str(uuid4()), ""])
def test_invalid_session(client, value):
    client.cookies.set(get_settings().cookie_name, value)
    assert client.get("/api/v1/profile").status_code == 401
    assert create(client).status_code == 201


@pytest.mark.parametrize(
    "change",
    [
        {"birth_date": "2025-02-29"},
        {"birth_date": "2100-02-29"},
        {"birth_date": "9999-12-31"},
        {"birth_date": "bad"},
        {"birth_date": 0},
        {"birth_date": None},
        {"interests": ["unknown"]},
        {"interests": ["science", "science"]},
        {"name": "x" * 81},
        {"id": str(uuid4())},
    ],
)
def test_validation(client, change):
    assert create(client, {**PAYLOAD, **change}).status_code == 422
    assert client.get("/api/v1/profile").status_code == 401


def test_optional_name_interests_and_today(client, monkeypatch):
    monkeypatch.setattr("app.profile.schemas.today", lambda: date(2026, 12, 9))
    result = create(client, {"birth_date": "2026-12-09", "name": "  "})
    assert result.status_code == 201
    assert result.json()["name"] is None
    assert result.json()["age"] == 0
    assert result.json()["interests"] == []


def test_csrf(client):
    for headers in [
        {},
        {"Origin": "https://evil.test", "X-Journal-Request": "1"},
        {"Origin": "http://localhost:5173"},
        {"Origin": "http://localhost:5173.evil.test", "X-Journal-Request": "1"},
    ]:
        assert client.post("/api/v1/profile", json=PAYLOAD, headers=headers).status_code == 403
    assert create(client).status_code == 201
    assert client.put("/api/v1/profile", json=PAYLOAD).status_code == 403


def test_persistent_rate_limit_and_spoofing(client):
    get_settings().profile_rate_limit = 2
    for index in range(2):
        client.cookies.clear()
        assert (
            client.post(
                "/api/v1/profile",
                json=PAYLOAD,
                headers={
                    **HEADERS,
                    "X-Real-IP": f"10.0.0.{index}",
                    "X-Forwarded-For": f"10.0.0.{index}",
                },
            ).status_code
            == 201
        )
    # A new app/client with the same DB still sees the limit.
    with TestClient(client.app) as reopened:
        response = create(reopened)
        assert response.status_code == 429
        assert int(response.headers["Retry-After"]) > 0


def test_rate_window_expires(client, monkeypatch):
    get_settings().profile_rate_limit = 1
    monkeypatch.setattr("app.core.security.time", lambda: 10000)
    assert create(client).status_code == 201
    client.cookies.clear()
    assert create(client).status_code == 429
    monkeypatch.setattr("app.core.security.time", lambda: 13600)
    assert create(client).status_code == 201


def test_trusted_proxy_ip():
    from starlette.requests import Request

    settings = get_settings()
    previous = settings.trusted_proxy_networks
    settings.trusted_proxy_networks = ["172.30.17.3/32"]
    try:

        def request(peer, header):
            return Request(
                {
                    "type": "http",
                    "client": (peer, 1234),
                    "headers": [(b"x-real-ip", header.encode())],
                }
            )

        assert client_ip(request("172.30.17.3", "203.0.113.10")) == "203.0.113.10"
        assert client_ip(request("172.30.17.4", "203.0.113.10")) == "172.30.17.4"
        assert client_ip(request("172.30.17.3", "invalid")) == "172.30.17.3"
    finally:
        settings.trusted_proxy_networks = previous


def test_interest_integrity(client):
    assert create(client).status_code == 201
    generator = client.app.dependency_overrides[get_db]()
    session = next(generator)
    try:
        existing = session.scalars(select(ProfileInterest)).first()
        session.expunge(existing)
        session.add(
            ProfileInterest(profile_id=existing.profile_id, category_id=existing.category_id)
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(ProfileInterest(profile_id=existing.profile_id, category_id="unknown"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        generator.close()


def test_secure_cookie(client):
    get_settings().cookie_secure = True
    assert "Secure" in create(client).headers["set-cookie"]


def test_logout_retains_profile_and_clears_cookie(client):
    from app.profile.models import Profile

    assert create(client).status_code == 201
    cookie = client.cookies.get(get_settings().cookie_name)
    response = client.post("/api/v1/profile/logout", headers=HEADERS)
    assert response.status_code == 204
    assert response.content == b""
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/profile").status_code == 401
    generator = client.app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        assert db.get(Profile, cookie).name == "Анна"
    finally:
        generator.close()
    assert create(client, {**PAYLOAD, "name": "Другой"}).json()["name"] == "Другой"
    assert client.cookies.get(get_settings().cookie_name) != cookie


def test_logout_csrf_and_idempotency(client):
    assert create(client).status_code == 201
    for headers in [{}, {"Origin": "https://evil.test", "X-Journal-Request": "1"}]:
        assert client.post("/api/v1/profile/logout", headers=headers).status_code == 403
        assert client.get("/api/v1/profile").status_code == 200
    assert client.post("/api/v1/profile/logout", headers=HEADERS).status_code == 204
    assert client.post("/api/v1/profile/logout", headers=HEADERS).status_code == 204
    client.cookies.set(get_settings().cookie_name, "invalid")
    assert client.post("/api/v1/profile/logout", headers=HEADERS).status_code == 204


def test_logout_secure_cookie_attributes(client):
    get_settings().cookie_secure = True
    response = client.post("/api/v1/profile/logout", headers=HEADERS)
    assert "Secure" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
