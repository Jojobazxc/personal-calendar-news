import asyncio
import logging
import math
from datetime import UTC

import httpx
from fastapi import HTTPException
from sqlalchemy import text

from app.core.models import WriteLimit
from app.news.fetch import fetch_source
from app.news.normalize import utc_now
from app.news.repository import active_sources, cleanup, save_results, sync_sources

logger = logging.getLogger(__name__)
GLOBAL_KEY = "news_refresh:global"


async def db_call(function, *args):
    task = asyncio.create_task(asyncio.to_thread(function, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


def reserve_manual(factory, seconds):
    now = int(utc_now().replace(tzinfo=UTC).timestamp() * 1000)
    with factory() as db:
        db.execute(text("BEGIN IMMEDIATE"))
        record = db.get(WriteLimit, GLOBAL_KEY)
        remaining = record.window_start + seconds * 1000 - now if record else 0
        if remaining > 0:
            raise HTTPException(
                429,
                "Обновление пока недоступно. Подождите немного.",
                headers={"Retry-After": str(math.ceil(remaining / 1000))},
            )
        if record:
            record.window_start = now
        else:
            db.add(WriteLimit(key=GLOBAL_KEY, window_start=now, attempts=1))
        db.commit()


class NewsUpdater:
    def __init__(self, factory, settings, client=None, fetcher=fetch_source):
        self.factory = factory
        self.settings = settings
        self.client = client or httpx.AsyncClient(
            timeout=settings.news_timeout_seconds,
            limits=httpx.Limits(max_connections=settings.news_concurrency),
        )
        self.fetcher = fetcher
        self.task = None
        self.timer = None
        self.lock = asyncio.Lock()
        self.closed = False

    @property
    def running(self):
        return self.task is not None and not self.task.done()

    async def start(self):
        if self.settings.news_enabled:
            await db_call(sync_sources, self.factory)
            await self.trigger()
            self.timer = asyncio.create_task(self.periodic())

    async def trigger(self, manual=False):
        async with self.lock:
            if self.closed or not self.settings.news_enabled:
                raise HTTPException(503, "Обновление новостей отключено.")
            if self.running:
                return False
            if manual:
                await db_call(
                    reserve_manual, self.factory, self.settings.news_manual_interval_seconds
                )
            self.task = asyncio.create_task(self.cycle())
            return True

    async def periodic(self):
        while True:
            await asyncio.sleep(self.settings.news_update_interval_seconds)
            await self.trigger()

    async def cycle(self):
        semaphore = asyncio.Semaphore(self.settings.news_concurrency)

        async def receive(source):
            async with semaphore:
                source.last_attempt_at = utc_now()
                try:
                    articles, validators = await self.fetcher(self.client, source, self.settings)
                    return source, articles, validators, None
                except Exception as exc:
                    logger.warning("RSS source %s failed: %s", source.id, exc)
                    return source, None, {}, "source_unavailable"

        try:
            await db_call(cleanup, self.factory, utc_now())
            sources = await db_call(active_sources, self.factory)
            results = await asyncio.gather(*(receive(source) for source in sources))
            await db_call(save_results, self.factory, results, utc_now())
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("News refresh failed")
        finally:
            await db_call(cleanup, self.factory, utc_now())

    async def close(self):
        self.closed = True
        tasks = [task for task in [self.timer, self.task] if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.client.aclose()
