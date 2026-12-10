"""Real integration check; deliberately separate from fixture-based automated tests.

Run via Compose exec -T backend python - < scripts/verify_news_sources.py.
Does not modify the database or load article pages.
"""
import asyncio
import json

import httpx

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.news.fetch import fetch_source
from app.news.normalize import stamp, utc_now
from app.news.repository import active_sources


async def main():
    settings = get_settings()
    semaphore = asyncio.Semaphore(settings.news_concurrency)
    statuses = {}

    async def response_hook(response):
        statuses[str(response.request.url)] = response.status_code

    async with httpx.AsyncClient(timeout=settings.news_timeout_seconds,
                                 event_hooks={"response": [response_hook]}) as client:
        async def probe(source):
            async with semaphore:
                result = dict(id=source.id, category=source.category_id, url=source.feed_url)
                # First request is unconditional so a zero count means genuinely no fresh items.
                source.etag = source.last_modified = None
                try:
                    articles, validators = await fetch_source(client, source, settings)
                    result.update(http_status=statuses.get(source.feed_url), fresh=len(articles),
                                  validators=validators, success=True)
                    if validators.get("etag") or validators.get("last_modified"):
                        source.etag = validators.get("etag")
                        source.last_modified = validators.get("last_modified")
                        await fetch_source(client, source, settings)
                        result["conditional_status"] = statuses.get(source.feed_url)
                except Exception as exc:
                    result.update(success=False, error=f"{type(exc).__name__}: {exc}",
                                  http_status=statuses.get(source.feed_url))
                return result
        results = await asyncio.gather(*(probe(row) for row in active_sources(SessionLocal)))
    print(json.dumps(dict(checked_at=stamp(utc_now()), sources=results), ensure_ascii=True))


asyncio.run(main())
