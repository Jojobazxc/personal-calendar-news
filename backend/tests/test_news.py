import asyncio
import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from defusedxml.common import DefusedXmlException
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.database import Base, build_engine, get_db
from app.news.fetch import fetch_source, public_host
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import canonical_url, parse_feed, publication_date, title_text
from app.news.repository import cleanup, save_results, sync_sources
from app.news.updater import NewsUpdater, reserve_manual
from app.profile.catalog import CATEGORIES
from app.profile.models import Category

NOW = datetime(2026, 12, 9, 12)
HEADERS = {"Origin": "http://localhost:5173", "X-Journal-Request": "1"}


def test_source_status_is_private_and_requires_profile(client):
    assert client.get("/api/v1/news/status").status_code == 401
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": []}
    )
    response = client.get("/api/v1/news/status")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json()["updating"] is False
    assert "items" not in response.json()


def test_source_status_uses_existing_read_limit(client, monkeypatch):
    from app.core.config import get_settings

    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": []}
    )
    monkeypatch.setattr(get_settings(), "news_read_profile_rate_limit", 1)
    assert client.get("/api/v1/news/status").status_code == 200
    limited = client.get("/api/v1/news/status")
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


def rss(items):
    return (
        "<rss><channel>"
        + "".join(
            f"<item><title>{title}</title><link>{url}</link><pubDate>{date}</pubDate></item>"
            for title, url, date in items
        )
        + "</channel></rss>"
    ).encode()


@pytest.fixture
def factory(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path / 'news.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        db.add_all(Category(id=key, label=label) for key, label in CATEGORIES.items())
        db.commit()
    yield factory
    engine.dispose()


def source(identifier="one", category="science"):
    return NewsSource(
        id=identifier,
        name="Редакция",
        feed_url=f"https://example.org/{identifier}",
        category_id=category,
        active=True,
    )


def article(url="https://example.org/article", published=NOW):
    return {"title": "Новый материал", "url": url, "canonical_url": url, "published_at": published}


def test_normalization_and_strict_freshness():
    body = rss(
        [
            (
                "&lt;b&gt;Текст&lt;/b&gt; &amp; новости",
                "https://EXAMPLE.org/a?utm_source=x&amp;id=7#part",
                "2026-12-09T12:00:00Z",
            ),
            ("Граница", "https://example.org/b", "2026-12-07T12:00:00Z"),
            ("Внутри", "https://example.org/c", "2026-12-07T12:00:00.000001Z"),
            ("Будущее", "https://example.org/d", "2026-12-09T12:00:00.000001Z"),
            ("Нет даты", "https://example.org/e", ""),
            ("Плохая дата", "https://example.org/f", "yesterday"),
            ("Без зоны", "https://example.org/g", "2026-12-09T12:00:00"),
            ("Опасная ссылка", "javascript:alert(1)", "2026-12-09T12:00:00Z"),
        ]
    )
    rows = parse_feed(body, NOW)
    assert [r["title"] for r in rows] == ["Текст & новости", "Внутри"]
    assert rows[0]["url"] == "https://example.org/a?id=7"
    assert title_text("<script>alert(1)</script>Обычный <em>текст</em>") == "Обычный текст"
    assert publication_date("Wed, 09 Dec 2026 15:00:00 +0300") == NOW
    assert (
        canonical_url("https://example.org/a?b=2&a=1&gclid=z&a=3#x")
        == "https://example.org/a?a=1&a=3&b=2"
    )
    assert canonical_url("https://example.org/?id=3&id=1") == "https://example.org/?id=3&id=1"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://u:p@example.org/a",
        "https://example.org/\nx",
        "//example.org/x",
    ],
)
def test_invalid_links(url):
    with pytest.raises(ValueError):
        canonical_url(url)


def test_atom_and_xml_safety():
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom</title>
    <link href="https://example.org/a"/><published>2026-12-09T12:00:00Z</published>
    </entry><entry><title>Only updated</title><link href="https://example.org/b"/>
    <updated>2026-12-09T12:00:00Z</updated></entry></feed>"""
    assert len(parse_feed(atom, NOW)) == 1
    with pytest.raises(DefusedXmlException):
        parse_feed(b'<!DOCTYPE rss [<!ENTITY a SYSTEM "file:///etc/passwd">]><rss/>', NOW)
    with pytest.raises(ValueError):
        parse_feed(b"<html><body>Error</body></html>", NOW)


def test_deduplication_and_category_are_stable(factory):
    first, second = source("a", "science"), source("b", "technology")
    with factory() as db:
        db.add_all([first, second])
        db.commit()
    results = [(second, [article()], {}, None), (first, [article()], {"etag": '"one"'}, None)]
    save_results(factory, results, NOW)
    with factory() as db:
        saved = db.scalar(select(NewsArticle))
        identifier = saved.id
        assert saved.category_id == "science" and saved.source_id == "a"
    save_results(factory, results[::-1], NOW + timedelta(minutes=1))
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(NewsArticle)) == 1
        assert db.scalar(select(NewsArticle.id)) == identifier
    cleanup(factory, NOW + timedelta(hours=48))
    save_results(factory, results, NOW + timedelta(hours=48))
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(NewsArticle)) == 0


def test_source_sync_preserves_state(factory):
    sync_sources(factory)
    with factory() as db:
        row = db.get(NewsSource, "science-nplus1")
        row.etag = '"v1"'
        row.last_error = "source_unavailable"
        row.last_success_at = NOW
        db.commit()
    sync_sources(factory)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(NewsSource)) == 18
        row = db.get(NewsSource, "science-nplus1")
        assert row.etag == '"v1"' and row.last_success_at == NOW
        assert row.last_error == "source_unavailable"


async def no_dns(*args):
    pass


def test_http_conditionals_304_and_headers(monkeypatch):
    monkeypatch.setattr("app.news.fetch.utc_now", lambda: NOW)
    seen = []

    def handler(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(
                200,
                headers={"etag": '"v1"', "last-modified": "Wed, 09 Dec 2026 12:00:00 GMT"},
                content=rss([("News", "https://example.org/a", "2026-12-09T12:00:00Z")]),
            )
        return httpx.Response(304)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            row = source()
            articles, validators = await fetch_source(client, row, Settings(), resolver=no_dns)
            assert len(articles) == 1
            row.etag = validators["etag"]
            row.last_modified = validators["last_modified"]
            result, _ = await fetch_source(client, row, Settings(), resolver=no_dns)
            assert result is None
            assert seen[1].headers["if-none-match"] == '"v1"'
            assert "if-modified-since" in seen[1].headers

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["size", "xml", "redirect", "http", "timeout", "encoding"])
def test_fetch_failures(kind):
    def handler(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("offline")
        if kind == "redirect":
            return httpx.Response(302, headers={"location": "https://evil.example/a"})
        if kind == "http":
            return httpx.Response(503)
        if kind == "size":
            return httpx.Response(200, headers={"content-length": "9000000"})
        if kind == "encoding":
            return httpx.Response(200, headers={"content-encoding": "br"})
        return httpx.Response(200, content=b"<rss><broken>")

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises((ValueError, httpx.HTTPError, SyntaxError)):
                await fetch_source(client, source(), Settings(), resolver=no_dns)

    asyncio.run(scenario())


def test_refresh_coalesces_and_shutdown_cancels(factory, monkeypatch):
    monkeypatch.setattr("app.news.updater.utc_now", lambda: NOW)
    with factory() as db:
        db.add(source())
        db.commit()

    async def scenario():
        entered, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def fetcher(*args):
            calls.append(1)
            entered.set()
            await release.wait()
            return [article()], {}

        updater = NewsUpdater(factory, Settings(), fetcher=fetcher)
        assert await updater.trigger(manual=True)
        await entered.wait()
        assert await updater.trigger(manual=True) is False
        assert await updater.trigger() is False
        release.set()
        await updater.task
        assert len(calls) == 1
        with pytest.raises(HTTPException) as exc:
            await updater.trigger(manual=True)
        assert exc.value.status_code == 429 and exc.value.headers["Retry-After"] == "60"
        release.clear()
        await updater.trigger()
        await asyncio.sleep(0.02)
        await updater.close()
        assert updater.task.done() and updater.client.is_closed

    asyncio.run(scenario())


def test_failed_cycle_still_cleans_up(factory, monkeypatch):
    row = source()
    with factory() as db:
        db.add(row)
        db.commit()
    save_results(factory, [(row, [article()], {}, None)], NOW)
    monkeypatch.setattr("app.news.updater.utc_now", lambda: NOW + timedelta(hours=48))

    async def fail(*args):
        raise httpx.ReadTimeout("offline")

    async def scenario():
        updater = NewsUpdater(factory, Settings(), fetcher=fail)
        await updater.trigger()
        await updater.task
        await updater.close()

    asyncio.run(scenario())
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(NewsArticle)) == 0
        assert db.get(NewsSource, row.id).last_error == "source_unavailable"


def test_global_manual_interval_persists_across_instances(factory, monkeypatch):
    monkeypatch.setattr("app.news.updater.utc_now", lambda: NOW)
    reserve_manual(factory, 60)
    with pytest.raises(HTTPException) as exc:
        reserve_manual(factory, 60)
    assert exc.value.headers["Retry-After"] == "60"
    monkeypatch.setattr("app.news.updater.utc_now", lambda: NOW + timedelta(seconds=60))
    reserve_manual(factory, 60)


@pytest.fixture
def news_client(client, monkeypatch):
    monkeypatch.setattr("app.news.router.utc_now", lambda: NOW)
    client.post(
        "/api/v1/profile", headers=HEADERS, json={"birth_date": "2000-01-01", "interests": []}
    )
    with next(client.app.dependency_overrides[get_db]()) as db:
        row = source()
        db.add(row)
        db.commit()
        row.last_success_at = NOW
        for i in range(5):
            db.add(
                NewsArticle(
                    **article(f"https://example.org/{i}"),
                    id=str(uuid4()),
                    source_id=row.id,
                    category_id=row.category_id,
                    fetched_at=NOW,
                )
            )
        db.commit()
    return client


def test_feed_pagination_expiry_and_auth(news_client, monkeypatch):
    client = news_client
    first = client.get("/api/v1/news/feed?limit=2").json()
    assert first["state"]["total"] == 5 and len(first["items"]) == 2
    assert first["state"]["status"] == "available"
    second = client.get(
        "/api/v1/news/feed", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()
    third = client.get(
        "/api/v1/news/feed", params={"limit": 2, "cursor": second["next_cursor"]}
    ).json()
    ids = [a["id"] for page in [first, second, third] for a in page["items"]]
    assert len(set(ids)) == 5 and third["next_cursor"] is None
    assert ids == sorted(ids, reverse=True)
    assert client.get("/api/v1/news/feed?cursor=bad").status_code == 422
    monkeypatch.setattr("app.news.router.utc_now", lambda: NOW + timedelta(hours=48))
    assert client.get("/api/v1/news/feed").json()["items"] == []
    client.cookies.clear()
    assert client.get("/api/v1/news/feed").status_code == 401
    assert client.post("/api/v1/news/refresh", headers=HEADERS).status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {"snapshot": 123},
        {"snapshot": NOW.isoformat(), "published": NOW.isoformat(), "id": 123},
    ],
)
def test_invalid_cursor_types_are_validation_errors(news_client, payload):
    cursor = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    assert news_client.get("/api/v1/news/feed", params={"cursor": cursor}).status_code == 422


def test_refresh_csrf_and_rate_limits(news_client, monkeypatch):
    from app.core.config import get_settings

    client = news_client
    assert client.post("/api/v1/news/refresh").status_code == 403

    class Stub:
        running = True

        async def trigger(self, manual=False):
            return False

    previous = client.app.state.news
    client.app.state.news = Stub()
    monkeypatch.setattr(get_settings(), "news_refresh_profile_rate_limit", 2)
    try:
        assert client.post("/api/v1/news/refresh", headers=HEADERS).status_code == 202
        assert client.post("/api/v1/news/refresh", headers=HEADERS).status_code == 202
        rejected = client.post("/api/v1/news/refresh", headers=HEADERS)
        assert rejected.status_code == 429 and int(rejected.headers["Retry-After"]) > 0
    finally:
        client.app.state.news = previous
    monkeypatch.setattr(get_settings(), "news_read_profile_rate_limit", 1)
    assert client.get("/api/v1/news/feed").status_code == 200
    assert client.get("/api/v1/news/feed").status_code == 429


def test_source_failure_states_and_inactive_sources(news_client):
    client = news_client
    with next(client.app.dependency_overrides[get_db]()) as db:
        row = db.get(NewsSource, "one")
        row.last_error = "source_unavailable"
        db.commit()
    result = client.get("/api/v1/news/feed").json()
    assert len(result["items"]) == 5 and result["state"]["status"] == "partial"
    with next(client.app.dependency_overrides[get_db]()) as db:
        for row in db.scalars(select(NewsArticle)):
            db.delete(row)
        db.commit()
    assert client.get("/api/v1/news/feed").json()["state"]["status"] == "unavailable"
    with next(client.app.dependency_overrides[get_db]()) as db:
        row = db.get(NewsSource, "one")
        row.last_error = None
        db.commit()
    assert client.get("/api/v1/news/feed").json()["state"]["status"] == "empty"
    with next(client.app.dependency_overrides[get_db]()) as db:
        db.get(NewsSource, "one").active = False
        db.commit()
    assert client.get("/api/v1/news/feed").json()["state"]["source_count"] == 0


def test_new_insertions_do_not_shift_next_page(news_client, monkeypatch):
    client = news_client
    first = client.get("/api/v1/news/feed?limit=2").json()
    later = NOW + timedelta(seconds=2)
    with next(client.app.dependency_overrides[get_db]()) as db:
        db.add(
            NewsArticle(
                **article("https://example.org/new", later),
                id=str(uuid4()),
                source_id="one",
                category_id="science",
                fetched_at=later,
            )
        )
        db.commit()
    monkeypatch.setattr("app.news.router.utc_now", lambda: later)
    second = client.get("/api/v1/news/feed", params={"cursor": first["next_cursor"]}).json()
    assert len(second["items"]) == 3
    assert all(row["url"] != "https://example.org/new" for row in second["items"])
    assert client.get("/api/v1/news/feed").json()["items"][0]["url"] == "https://example.org/new"


def test_background_cycle_runs_without_holding_database_lock(factory, monkeypatch):
    monkeypatch.setattr("app.news.updater.utc_now", lambda: NOW)
    seen = []
    concurrent = 0
    maximum = 0

    async def fetcher(client, row, settings):
        nonlocal concurrent, maximum
        concurrent += 1
        maximum = max(maximum, concurrent)
        # This write must succeed while external requests are in progress.
        if row.id == "cars-autonews":
            await asyncio.to_thread(reserve_manual, factory, 1)
        await asyncio.sleep(0.01)
        seen.append(row.id)
        concurrent -= 1
        return [], {}

    async def scenario():
        updater = NewsUpdater(factory, Settings(news_concurrency=2), fetcher=fetcher)
        await updater.start()
        assert updater.running and updater.timer is not None
        await updater.task
        assert len(seen) == 18
        assert maximum == 2
        await updater.close()

    asyncio.run(scenario())


def test_304_preserves_article_identity_and_source_validators(factory):
    row = source()
    with factory() as db:
        db.add(row)
        db.commit()
    save_results(factory, [(row, [article()], {"etag": '"v1"'}, None)], NOW)
    with factory() as db:
        identifier = db.scalar(select(NewsArticle.id))
    save_results(
        factory,
        [(row, None, {"etag": None, "last_modified": None}, None)],
        NOW + timedelta(minutes=15),
    )
    with factory() as db:
        stored = db.get(NewsSource, row.id)
        assert stored.etag == '"v1"' and stored.last_success_at == NOW + timedelta(minutes=15)
        assert db.scalar(select(NewsArticle.id)) == identifier


def test_replacing_inactive_feed_preserves_existing_article_id_and_category(factory):
    old, new = source("old"), source("new")
    with factory() as db:
        db.add_all([old, new])
        db.commit()
    save_results(factory, [(old, [article()], {}, None)], NOW)
    with factory() as db:
        identifier = db.scalar(select(NewsArticle.id))
        db.get(NewsSource, old.id).active = False
        db.commit()
    save_results(factory, [(new, [article()], {}, None)], NOW + timedelta(minutes=1))
    with factory() as db:
        stored = db.get(NewsArticle, identifier)
        assert stored.source_id == new.id and stored.category_id == "science"
        assert db.scalar(select(func.count()).select_from(NewsArticle)) == 1


def test_global_cooldown_serializes_independent_callers(factory, monkeypatch):
    monkeypatch.setattr("app.news.updater.utc_now", lambda: NOW)

    def attempt(_):
        try:
            reserve_manual(factory, 60)
            return 202
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(attempt, range(4)))
    assert sorted(statuses) == [202, 429, 429, 429]


def test_public_destination_validation(monkeypatch):
    monkeypatch.setattr(
        "app.news.fetch.socket.getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("127.0.0.1", 443))],
    )
    with pytest.raises(ValueError, match="unsafe_destination"):
        asyncio.run(public_host("example.org", 443))


def test_streaming_size_limit_without_content_length():
    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(3):
                yield b"x" * 600

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=Body()))
        ) as client:
            with pytest.raises(ValueError, match="response_too_large"):
                await fetch_source(
                    client, source(), Settings(news_max_response_bytes=1024), resolver=no_dns
                )

    asyncio.run(scenario())


def test_periodic_refresh_starts_a_new_cycle(factory):
    async def scenario():
        count = 0
        second = asyncio.Event()

        async def fetcher(*args):
            nonlocal count
            count += 1
            if count >= 2:
                second.set()
            return [], {}

        with factory() as db:
            db.add(source())
            db.commit()
        # Short test-only interval; production validation remains >= 10 seconds.
        settings = Settings().model_copy(update={"news_update_interval_seconds": 0.01})
        updater = NewsUpdater(factory, settings, fetcher=fetcher)
        await updater.start()
        await asyncio.wait_for(second.wait(), timeout=2)
        await updater.close()
        assert count >= 2

    asyncio.run(scenario())
