import math
from datetime import UTC

from sqlalchemy import func, select

from app.core.models import WriteLimit
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp
from app.news.updater import GLOBAL_KEY


def state(db, updater, now):
    sources = list(db.scalars(select(NewsSource).where(NewsSource.active).order_by(NewsSource.id)))
    total, oldest, last_received = db.execute(
        select(func.count(), func.min(NewsArticle.published_at), func.max(NewsArticle.fetched_at))
        .select_from(NewsArticle)
        .join(NewsSource, NewsArticle.source_id == NewsSource.id)
        .where(
            NewsSource.active,
            NewsArticle.published_at > now - MAX_AGE,
            NewsArticle.published_at <= now,
        )
    ).one()
    failed = sum(bool(s.last_error) for s in sources)
    checked = sum(s.last_success_at is not None for s in sources)
    loading = updater.running and not checked and not total
    status = (
        "loading"
        if loading
        else "unavailable"
        if not total and (failed == len(sources) or not checked)
        else "empty"
        if not total
        else "partial"
        if failed
        else "available"
    )
    record = db.get(WriteLimit, GLOBAL_KEY)
    epoch = now.replace(tzinfo=UTC).timestamp()
    retry = (
        max(
            0,
            math.ceil(
                record.window_start / 1000 + updater.settings.news_manual_interval_seconds - epoch
            ),
        )
        if record
        else 0
    )
    successes = [s.last_success_at for s in sources if s.last_success_at]
    return {
        "status": status,
        "updating": updater.running,
        "total": total,
        "source_count": len(sources),
        "failed_sources": failed,
        "last_success_at": stamp(max(successes)) if successes else None,
        "last_received_at": stamp(last_received),
        "can_refresh": updater.settings.news_enabled and not updater.running and retry == 0,
        "retry_after": retry,
        "poll_after_seconds": min(30, max(1, math.ceil((oldest + MAX_AGE - now).total_seconds())))
        if oldest
        else 30,
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "category_id": s.category_id,
                "has_error": bool(s.last_error),
                "last_attempt_at": stamp(s.last_attempt_at),
                "last_success_at": stamp(s.last_success_at),
            }
            for s in sources
        ],
    }
