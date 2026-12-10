from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from itertools import groupby
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import delete, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.news.models import NewsArticle, NewsSource
from app.news.repository import cleanup
from app.profile.models import Profile
from app.recommendations.config import RankingConfig
from app.recommendations.diversity import diversify
from app.recommendations.models import CategoryPreference, NewsReaction
from app.recommendations.ranking import category_weights, rate
from app.recommendations.service import personalization, react, reset

NOW = datetime(2026, 12, 9, 12)
BASE = "/api/v1/recommendations"
HEADERS = {"Origin": "http://localhost:5173", "X-Journal-Request": "1"}


@pytest.mark.parametrize("hours,freshness", [(0, 1), (6, 0.875), (0.5, 1 - 0.5 / 48), (24, 0.5)])
def test_exact_freshness(hours, freshness):
    config = RankingConfig()
    result = rate(NOW - timedelta(hours=hours), NOW, category_weights(False, 0, 0, config), config)
    assert result["freshness"] == pytest.approx(freshness)
    assert result["age_hours"] == pytest.approx(hours)


@pytest.mark.parametrize("count", [0, 1, 3, 5, 10, 20, 50, 1000000])
def test_inertia_symmetry_and_asymptote(count):
    config = RankingConfig()
    positive = category_weights(False, count, 0, config)["adaptation"]
    assert positive == pytest.approx(0.5 * count / (count + 10))
    assert 0 <= positive < 0.5
    assert category_weights(False, 0, count, config)["adaptation"] == -positive
    assert category_weights(False, count, count, config)["adaptation"] == 0


def test_inertia_marginal_influence_decreases():
    values = [category_weights(False, n, 0, RankingConfig())["adaptation"] for n in range(60)]
    changes = [b - a for a, b in zip(values, values[1:], strict=False)]
    assert all(0 < b < a for a, b in zip(changes, changes[1:], strict=False))


def test_priority_summary_empty_ties_and_negative_signals():
    config = RankingConfig()

    def category(identifier, selected=False, likes=0, dislikes=0):
        return {
            "category_id": identifier,
            "category": identifier,
            "likes_count": likes,
            "dislikes_count": dislikes,
            **category_weights(selected, likes, dislikes, config),
        }

    empty = personalization([category("cars"), category("science")], config)
    assert empty["highlights"] == [] and "Выберите интересы" in empty["summary"]
    values = [category(c, True) for c in ["science", "cars", "technology", "culture"]]
    summary = personalization(values, config)
    assert [c["category_id"] for c in summary["highlights"]] == ["cars", "culture", "science"]
    assert summary["equal_priority_note"] and "пока основывается" in summary["summary"]
    summary = personalization([category("cars", likes=1), category("science", dislikes=4)], config)
    assert [c["category_id"] for c in summary["highlights"]] == ["cars"]
    assert "Учли" in summary["highlights"][0]["explanation"]


def test_existing_counts_use_new_formula_without_reset(journal):
    client, engine, profile_id, _ = journal
    with Session(engine) as db:
        db.add(
            CategoryPreference(
                profile_id=profile_id,
                category_id="technology",
                likes_count=20,
                dislikes_count=5,
                updated_at=NOW,
            )
        )
        db.commit()
    value = prefs(client)["technology"]
    assert (value["likes_count"], value["dislikes_count"]) == (20, 5)
    assert value["adaptation"] == pytest.approx(7.5 / 35)


def test_entire_sequence_after_mutations_and_small_page_boundaries(journal):
    client, _, _, ids = journal
    for operation in [
        lambda: put(client, ids[0], "like"),
        lambda: put(client, ids[7], "like"),
        lambda: client.put(
            "/api/v1/profile",
            headers=HEADERS,
            json={"birth_date": "2000-01-01", "interests": ["cars"]},
        ),
        lambda: client.post(f"{BASE}/reset", headers=HEADERS),
    ]:
        assert operation().status_code == 200
        cursor, items, snapshot = None, [], None
        while True:
            response = client.get(
                f"{BASE}/feed", params={"limit": 2, **({"cursor": cursor} if cursor else {})}
            )
            assert response.status_code == 200
            body = response.json()
            snapshot = snapshot or body["snapshot_id"]
            assert body["snapshot_id"] == snapshot and body["valid_for_ms"] > 0
            items.extend(body["items"])
            cursor = body["next_cursor"]
            if not cursor:
                break
        assert len(set(item["id"] for item in items)) == len(items)
        assert max(len(list(g)) for _, g in groupby(item["category_id"] for item in items)) <= 3


@pytest.mark.parametrize(
    "age", [timedelta(hours=48), timedelta(hours=49), -timedelta(microseconds=1)]
)
def test_outside_lifetime(age):
    config = RankingConfig()
    assert rate(NOW - age, NOW, category_weights(True, 10, 0, config), config) is None


def test_published_formula_and_unrounded_values():
    config = RankingConfig()
    weights = category_weights(True, 3, 0, config)
    ranked = rate(NOW - timedelta(hours=6), NOW, weights, config)
    assert ranked["adaptation"] == pytest.approx(1.5 / 13)
    assert ranked["preference"] == pytest.approx(0.65 + 1.5 / 13)
    assert ranked["score"] == pytest.approx(52.5 + 40 * (0.65 + 1.5 / 13))
    assert ranked["freshness_points"] == pytest.approx(52.5)
    assert ranked["preference_points"] == pytest.approx(40 * (0.65 + 1.5 / 13))
    assert ranked["display_score"] == 83.12
    close = rate(NOW - timedelta(microseconds=1), NOW, weights, config)
    assert close["freshness"] < 1 and close["freshness"] > 0.999999999
    assert category_weights(False, 0, 0, config)["base_weight"] == 0.35
    assert category_weights(True, 0, 0, config)["base_weight"] == 0.65


@pytest.mark.parametrize(
    "likes,dislikes,selected,adaptation,preference",
    [
        (0, 0, False, 0, 0.35),
        (10, 0, True, 0.25, 0.9),
        (9, 0, True, 4.5 / 19, 0.65 + 4.5 / 19),
        (0, 10, False, -0.25, 0.1),
        (5, 5, True, 0, 0.65),
        (2, 3, False, -0.5 / 15, 0.35 - 0.5 / 15),
    ],
)
def test_adaptation_bounds(likes, dislikes, selected, adaptation, preference):
    result = category_weights(selected, likes, dislikes, RankingConfig())
    assert result["adaptation"] == pytest.approx(adaptation)
    assert result["preference"] == pytest.approx(preference)


@pytest.mark.parametrize(
    "params",
    [
        {"freshness_weight": 0.9},
        {"adaptation_inertia": 0},
        {"adaptation_inertia": -1},
        {"adaptation_max": 0},
        {"other_base": 0.8},
        {"selected_base": float("nan")},
        {"max_category_run": 4},
        {"score_scale": 200},
    ],
)
def test_config_validation(params):
    with pytest.raises(ValidationError):
        RankingConfig(**params)


def test_diversity_example_and_termination():
    categories = ["technology"] * 5 + ["cars", "science", "sports"]
    scores = [98, 96, 94, 92, 90, 85, 82, 75]
    items = [
        {
            "id": str(i),
            "category_id": c,
            "ranking": {"score": score, "explanations": [], "diversity_promoted": False},
        }
        for i, (c, score) in enumerate(zip(categories, scores, strict=True))
    ]
    result = diversify(items, 3)
    assert [i["ranking"]["score"] for i in result] == [98, 96, 94, 85, 92, 90, 82, 75]
    assert result[3]["ranking"]["diversity_promoted"]
    assert not result[6]["ranking"]["diversity_promoted"]
    assert len(diversify(items[:5], 3)) == 3
    assert items[5]["ranking"]["explanations"] == []


@pytest.fixture
def journal(client, monkeypatch):
    monkeypatch.setattr("app.recommendations.router.utc_now", lambda: NOW)
    assert (
        client.post(
            "/api/v1/profile",
            headers=HEADERS,
            json={"name": "Тест", "birth_date": "2000-01-01", "interests": ["technology"]},
        ).status_code
        == 201
    )
    with next(client.app.dependency_overrides[get_db]()) as db:
        profile_id = db.scalar(select(Profile.id))
        engine = db.get_bind()
        for category in ["technology", "cars", "science"]:
            db.add(
                NewsSource(
                    id=category,
                    name=category,
                    category_id=category,
                    feed_url=f"https://example.org/{category}",
                    active=True,
                    last_success_at=NOW,
                )
            )
        db.commit()
        ids = []
        for index, category in enumerate(["technology"] * 7 + ["cars"] * 4 + ["science"] * 4):
            identifier = str(uuid4())
            ids.append(identifier)
            db.add(
                NewsArticle(
                    id=identifier,
                    source_id=category,
                    category_id=category,
                    title=f"Новость {index}",
                    url=f"https://example.org/a/{index}",
                    canonical_url=f"https://example.org/a/{index}",
                    published_at=NOW - timedelta(hours=6, minutes=index),
                    fetched_at=NOW,
                )
            )
        db.commit()
    return client, engine, profile_id, ids


def put(client, identifier, reaction, epoch=None):
    return client.put(
        f"{BASE}/reactions/{identifier}",
        json={"reaction": reaction},
        headers={**HEADERS, **({"X-Adaptation-Epoch": str(epoch)} if epoch is not None else {})},
    )


def prefs(client):
    response = client.get(f"{BASE}/preferences")
    assert response.status_code == 200, response.text
    return {row["category_id"]: row for row in response.json()["categories"]}


def test_feed_matches_formula_and_explains_diversity(journal):
    client, _, _, ids = journal
    first = client.get(f"{BASE}/feed?limit=2")
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["items"][0]["ranking"]["score"] == pytest.approx(78.5)
    assert body["items"][0]["ranking"]["selected"]
    assert "private" in first.headers["cache-control"]
    seen = list(body["items"])
    cursor = body["next_cursor"]
    while cursor:
        page = client.get(f"{BASE}/feed", params={"limit": 2, "cursor": cursor})
        assert page.status_code == 200, page.text
        assert page.json()["computed_at"] == body["computed_at"]
        seen.extend(page.json()["items"])
        cursor = page.json()["next_cursor"]
    assert len({row["id"] for row in seen}) == len(seen) == len(ids) - 1
    assert max(len(list(g)) for _, g in groupby(row["category_id"] for row in seen)) <= 3
    promoted = [row for row in seen if row["ranking"]["diversity_promoted"]]
    assert promoted and all(
        "разнообразия" in row["ranking"]["explanations"][-1] for row in promoted
    )


def test_reaction_transitions_are_idempotent(journal):
    client, _, _, ids = journal
    for desired, counts in [
        (None, (0, 0)),
        ("like", (1, 0)),
        ("like", (1, 0)),
        ("dislike", (0, 1)),
        ("dislike", (0, 1)),
        ("like", (1, 0)),
        (None, (0, 0)),
        (None, (0, 0)),
    ]:
        result = put(client, ids[0], desired)
        assert result.status_code == 200, result.text
        row = prefs(client)["technology"]
        assert (row["likes_count"], row["dislikes_count"]) == counts
        assert client.get(f"{BASE}/reactions/{ids[0]}").json()["reaction"] == desired


def test_counters_not_clamped_and_survive_news_cleanup(journal, monkeypatch):
    client, engine, profile_id, ids = journal
    with Session(engine) as db:
        for i in range(7):
            db.execute(text("BEGIN IMMEDIATE"))
            react(db, profile_id, ids[i], "like", NOW)
        assert db.get(CategoryPreference, (profile_id, "technology")).likes_count == 7
    assert prefs(client)["technology"]["adaptation"] == pytest.approx(3.5 / 17)
    assert put(client, ids[0], None).status_code == 200
    assert prefs(client)["technology"]["likes_count"] == 6
    assert prefs(client)["technology"]["adaptation"] == pytest.approx(3 / 16)
    cleanup(lambda: Session(engine), NOW + timedelta(hours=48))
    with Session(engine) as db:
        assert list(db.scalars(select(NewsReaction))) == []
        assert db.get(CategoryPreference, (profile_id, "technology")).likes_count == 6
    assert put(client, ids[1], "dislike").status_code == 410


def test_interest_changes_preserve_adaptation_and_invalidate_cursor(journal):
    client, _, _, ids = journal
    assert put(client, ids[0], "like").status_code == 200
    cursor = client.get(f"{BASE}/feed?limit=2").json()["next_cursor"]
    result = client.put(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": ["cars"]}
    )
    assert result.status_code == 200
    values = prefs(client)
    assert values["cars"]["base_weight"] == 0.65
    assert values["technology"]["likes_count"] == 1
    assert values["technology"]["base_weight"] == 0.35
    assert client.get(f"{BASE}/feed", params={"cursor": cursor}).status_code == 409
    client.put(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": []}
    )
    assert all(v["base_weight"] == 0.35 for v in prefs(client).values())


def test_reset_generation_blocks_late_reactions_and_duplicate_reset(journal):
    client, _, _, ids = journal
    assert put(client, ids[0], "like", 0).status_code == 200
    cursor = client.get(f"{BASE}/feed?limit=2").json()["next_cursor"]
    result = client.post(f"{BASE}/reset", headers={**HEADERS, "X-Adaptation-Epoch": "0"})
    assert result.status_code == 200 and result.json()["adaptation_epoch"] == 1
    assert put(client, ids[1], "like", 0).status_code == 409
    assert put(client, ids[1], "like", 1).status_code == 200
    duplicate = client.post(f"{BASE}/reset", headers={**HEADERS, "X-Adaptation-Epoch": "0"})
    assert duplicate.json()["adaptation_epoch"] == 1
    assert prefs(client)["technology"]["likes_count"] == 1
    assert client.get(f"{BASE}/feed", params={"cursor": cursor}).status_code == 409
    assert client.get("/api/v1/profile").json()["interests"] == ["technology"]


@pytest.mark.parametrize("desired", ["like", "dislike", None])
def test_concurrent_idempotency(journal, desired):
    _, engine, profile_id, ids = journal

    def write(_):
        with Session(engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            react(db, profile_id, ids[0], desired, NOW)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(write, range(8)))
    with Session(engine) as db:
        row = db.get(CategoryPreference, (profile_id, "technology"))
        expected = (1, 0) if desired == "like" else (0, 1) if desired == "dislike" else (0, 0)
        assert ((row.likes_count, row.dislikes_count) if row else (0, 0)) == expected
        if row:
            assert row.likes_count + row.dislikes_count == 1


def test_concurrent_different_news_do_not_lose_counts(journal):
    _, engine, profile_id, ids = journal

    def write(identifier):
        with Session(engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            react(db, profile_id, identifier, "like", NOW)

    with ThreadPoolExecutor(max_workers=7) as pool:
        list(pool.map(write, ids[:7]))
    with Session(engine) as db:
        assert db.get(CategoryPreference, (profile_id, "technology")).likes_count == 7


def test_profile_isolation_and_auth_csrf(journal):
    client, _, _, ids = journal
    assert client.put(f"{BASE}/reactions/{ids[0]}", json={"reaction": "like"}).status_code == 403
    assert client.post(f"{BASE}/reset").status_code == 403
    put(client, ids[0], "like")
    cursor = client.get(f"{BASE}/feed?limit=2").json()["next_cursor"]
    client.cookies.clear()
    assert client.get(f"{BASE}/feed").status_code == 401
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2001-01-01", "interests": []}
    )
    assert prefs(client)["technology"]["likes_count"] == 0
    assert client.get(f"{BASE}/reactions/{ids[0]}").json()["reaction"] is None
    assert client.get(f"{BASE}/feed", params={"cursor": cursor}).status_code == 409


def test_expiry_and_source_changes_invalidate_snapshot(journal, monkeypatch):
    client, engine, _, ids = journal
    cursor = client.get(f"{BASE}/feed?limit=2").json()["next_cursor"]
    with Session(engine) as db:
        db.get(NewsSource, "cars").active = False
        db.commit()
    continued = client.get(f"{BASE}/feed", params={"cursor": cursor})
    assert continued.status_code == 200 and continued.json()["refresh_required"]
    assert all(item["category_id"] != "cars" for item in continued.json()["items"])
    assert put(client, ids[7], "like").status_code == 410
    monkeypatch.setattr("app.recommendations.router.utc_now", lambda: NOW + timedelta(hours=42))
    assert put(client, ids[0], "like").status_code == 410
    assert client.get(f"{BASE}/feed").json()["items"] == []


def test_bounded_queries_and_no_network(journal, monkeypatch):
    client, engine, _, _ = journal
    import httpx

    monkeypatch.setattr(
        httpx.AsyncClient, "send", lambda *a, **kw: pytest.fail("Unexpected network")
    )
    queries = []

    def capture(conn, cursor, statement, params, context, many):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        assert client.get(f"{BASE}/feed?limit=50").status_code == 200
        first = sum(q.lstrip().upper().startswith("SELECT") for q in queries)
        with Session(engine) as db:
            for i in range(60):
                db.add(
                    NewsArticle(
                        id=str(uuid4()),
                        source_id="technology",
                        category_id="technology",
                        title="Additional",
                        url=f"https://example.org/extra/{i}",
                        canonical_url=f"https://example.org/extra/{i}",
                        published_at=NOW,
                        fetched_at=NOW,
                    )
                )
            db.commit()
        queries.clear()
        assert client.get(f"{BASE}/feed?limit=50").status_code == 200
        assert sum(q.lstrip().upper().startswith("SELECT") for q in queries) == first
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert first <= 16


def test_reaction_validation_and_rate_limits(journal, monkeypatch):
    client, _, _, ids = journal
    assert put(client, ids[0], "neutral").status_code == 422
    assert (
        client.put(
            f"{BASE}/reactions/{ids[0]}",
            headers=HEADERS,
            json={"reaction": "like", "category_id": "cars"},
        ).status_code
        == 422
    )
    monkeypatch.setattr(get_settings(), "reaction_profile_rate_limit", 1)
    # Invalid bodies also count toward the write request limit.
    result = put(client, ids[0], "like")
    assert result.status_code == 429 and int(result.headers["Retry-After"]) > 0
    monkeypatch.setattr(get_settings(), "adaptation_reset_profile_rate_limit", 1)
    assert client.post(f"{BASE}/reset", headers=HEADERS).status_code == 200
    assert client.post(f"{BASE}/reset", headers=HEADERS).status_code == 429


def test_preferences_integrity_constraints(journal):
    _, engine, profile_id, _ = journal
    for values in [(-1, 0), (0, -1), (0.5, 0)]:
        with Session(engine) as db:
            db.add(
                CategoryPreference(
                    profile_id=profile_id,
                    category_id="cars",
                    likes_count=values[0],
                    dislikes_count=values[1],
                    updated_at=NOW,
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()


def test_cleanup_and_reaction_race_preserves_adaptation(journal):
    _, engine, profile_id, ids = journal

    def remove():
        with Session(engine) as db:
            db.execute(delete(NewsArticle).where(NewsArticle.id == ids[0]))
            db.commit()

    def write():
        from fastapi import HTTPException

        with Session(engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            try:
                react(db, profile_id, ids[0], "like", NOW)
            except HTTPException as exc:
                assert exc.status_code == 410

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda fn: fn(), [remove, write]))
    with Session(engine) as db:
        assert db.get(NewsReaction, (profile_id, ids[0])) is None
        row = db.get(CategoryPreference, (profile_id, "technology"))
        assert row is None or row.likes_count == 1


def test_reset_and_late_reaction_are_serialized_by_generation(journal):
    _, engine, profile_id, ids = journal

    def action(kind):
        from fastapi import HTTPException

        with Session(engine) as db:
            db.execute(text("BEGIN IMMEDIATE"))
            if kind == "reset":
                reset(db, profile_id, 0)
            else:
                try:
                    react(db, profile_id, ids[0], "like", NOW, 0)
                except HTTPException as exc:
                    assert exc.status_code == 409

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(action, ["reset", "reaction"]))
    with Session(engine) as db:
        assert list(db.scalars(select(NewsReaction))) == []
        assert list(db.scalars(select(CategoryPreference))) == []
        assert db.get(Profile, profile_id).adaptation_epoch == 1


def test_snapshot_reuses_fixed_time_and_expires(journal, monkeypatch):
    client, _, _, _ = journal
    original = client.get(f"{BASE}/feed?limit=2").json()
    monkeypatch.setattr("app.recommendations.router.utc_now", lambda: NOW + timedelta(seconds=10))
    same = client.get(f"{BASE}/feed?limit=2").json()
    assert same["computed_at"] != original["computed_at"]
    assert same["items"][0]["ranking"]["score"] < original["items"][0]["ranking"]["score"]
    assert client.get(f"{BASE}/feed", params={"cursor": original["next_cursor"]}).status_code == 200
    monkeypatch.setattr("app.recommendations.router.utc_now", lambda: NOW + timedelta(seconds=901))
    assert client.get(f"{BASE}/feed", params={"cursor": original["next_cursor"]}).status_code == 409
    updated = client.get(f"{BASE}/feed").json()
    assert updated["items"][0]["ranking"]["score"] < original["items"][0]["ranking"]["score"]


def test_reactions_preserve_snapshot_and_current_reactions_overlay(journal):
    client, _, _, _ = journal
    first = client.get(f"{BASE}/feed?limit=2").json()
    second = client.get(f"{BASE}/feed", params={"limit": 2, "cursor": first["next_cursor"]}).json()
    target = second["items"][1]
    assert put(client, target["id"], "like").status_code == 200
    same = client.get(f"{BASE}/feed", params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert same["snapshot_id"] == first["snapshot_id"]
    assert [i["id"] for i in same["items"]] == [i["id"] for i in second["items"]]
    assert same["items"][1]["ranking"] == target["ranking"]
    assert same["items"][1]["reaction"] == "like"
    status = client.get(
        f"{BASE}/status", params={"snapshot_id": first["snapshot_id"], "through": 4}
    ).json()
    assert status["update_available"] and not status["refresh_required"]
    assert status["reactions"][target["id"]] == "like"
    fresh = client.get(f"{BASE}/feed").json()
    rated = next(i for i in fresh["items"] if i["id"] == target["id"])
    assert not rated["ranking"]["unexplored_category"]


def test_status_does_not_rank_and_expired_cursor_retains_valid_loaded_items(journal, monkeypatch):
    client, _, _, _ = journal
    first = client.get(f"{BASE}/feed?limit=2").json()
    monkeypatch.setattr(
        "app.recommendations.service.build_feed", lambda *a: pytest.fail("Rank on status")
    )
    monkeypatch.setattr("app.recommendations.router.utc_now", lambda: NOW + timedelta(seconds=901))
    status = client.get(
        f"{BASE}/status", params={"snapshot_id": first["snapshot_id"], "through": 2}
    ).json()
    assert status["cursor_expired"] and status["refresh_required"]
    assert status["allowed_ids"] == [i["id"] for i in first["items"]]
    assert len(client.app.state.recommendations.entries) == 1


def test_balanced_and_negative_counts_are_not_unexplored(journal):
    client, engine, profile_id, _ = journal
    with Session(engine) as db:
        db.add(
            CategoryPreference(
                profile_id=profile_id,
                category_id="cars",
                likes_count=2,
                dislikes_count=2,
                updated_at=NOW,
            )
        )
        db.add(
            CategoryPreference(
                profile_id=profile_id,
                category_id="science",
                likes_count=0,
                dislikes_count=1,
                updated_at=NOW,
            )
        )
        db.commit()
    items = client.get(f"{BASE}/feed?limit=50").json()["items"]
    assert all(not i["ranking"]["unexplored_category"] for i in items)


def test_score_tie_breaking_uses_time_then_id():
    from types import SimpleNamespace

    from app.recommendations.service import build_feed

    config = RankingConfig()
    weights = {
        "category_id": "science",
        "category": "Наука",
        "likes_count": 0,
        "dislikes_count": 0,
        **category_weights(False, 0, 0, config),
    }
    rows = [
        (
            SimpleNamespace(
                id=identifier,
                title="Title",
                url="https://example.org/a",
                category_id="science",
                published_at=NOW,
            ),
            "Source",
        )
        for identifier in ["b", "a", "c"]
    ]
    ordered = build_feed([weights], rows, {}, NOW, config)
    assert [r["id"] for r in ordered] == ["a", "b", "c"]
    rows[1][0].published_at = NOW - timedelta(microseconds=1)
    ordered = build_feed([weights], rows, {}, NOW, config)
    assert [r["id"] for r in ordered] == ["b", "c", "a"]


def test_snapshot_store_bounds_and_profile_binding():
    from fastapi import HTTPException

    from app.core.config import Settings
    from app.recommendations.snapshots import SnapshotStore

    store = SnapshotStore()
    settings = Settings(recommendations_snapshot_limit=1)
    snapshot = store.create("first", "same", NOW, [{}, {}], settings)
    cursor = store.cursor(snapshot, 1)
    with pytest.raises(HTTPException):
        store.resolve(cursor, "second", "same", NOW)
    store.create("second", "same", NOW, [{}, {}], settings)
    assert len(store.entries) == 1
    with pytest.raises(HTTPException):
        store.resolve(cursor, "first", "same", NOW)


def test_new_articles_do_not_shift_existing_snapshot_pages(journal):
    client, engine, _, _ = journal
    original = client.get(f"{BASE}/feed?limit=3").json()
    identifier = str(uuid4())
    with Session(engine) as db:
        db.add(
            NewsArticle(
                id=identifier,
                source_id="technology",
                category_id="technology",
                title="Just arrived",
                url="https://example.org/arrived",
                canonical_url="https://example.org/arrived",
                published_at=NOW,
                fetched_at=NOW,
            )
        )
        db.commit()
    rest = client.get(f"{BASE}/feed", params={"cursor": original["next_cursor"], "limit": 50})
    assert rest.status_code == 200, rest.text
    assert identifier not in {item["id"] for item in rest.json()["items"]}
    assert not {item["id"] for item in original["items"]} & {
        item["id"] for item in rest.json()["items"]
    }
    assert client.get(f"{BASE}/feed").json()["items"][0]["id"] == identifier


def test_expired_article_id_is_not_reused(journal):
    from app.news.repository import save_results

    _, engine, _, ids = journal
    with Session(engine) as db:
        original = db.get(NewsArticle, ids[0])
        canonical = original.canonical_url
        source = db.get(NewsSource, original.source_id)
    factory = lambda: Session(engine)  # noqa: E731
    later = NOW + timedelta(hours=48)
    cleanup(factory, later)
    save_results(
        factory,
        [
            (
                source,
                [
                    {
                        "title": "New edition",
                        "url": canonical,
                        "canonical_url": canonical,
                        "published_at": later,
                    }
                ],
                {},
                None,
            )
        ],
        later,
    )
    with Session(engine) as db:
        assert (
            db.scalar(select(NewsArticle.id).where(NewsArticle.canonical_url == canonical))
            != ids[0]
        )
