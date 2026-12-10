"""Read-only integration evidence, run inside the backend container."""
import json

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp, utc_now
from app.profile.models import Category

with SessionLocal() as db:
    now = utc_now()
    sources = []
    for row in db.scalars(select(NewsSource).where(NewsSource.active).order_by(NewsSource.id)):
        count = db.scalar(select(func.count()).select_from(NewsArticle).where(
            NewsArticle.source_id == row.id, NewsArticle.published_at > now - MAX_AGE,
            NewsArticle.published_at <= now))
        sources.append(dict(id=row.id, name=row.name, category=row.category_id, url=row.feed_url,
                            fresh=count, error=row.last_error, attempt=stamp(row.last_attempt_at),
                            success=stamp(row.last_success_at), etag=row.etag,
                            last_modified=row.last_modified))
    counts = {category: db.scalar(select(func.count()).select_from(NewsArticle).join(
        NewsSource, NewsArticle.source_id == NewsSource.id).where(
        NewsSource.active, NewsArticle.category_id == category, NewsArticle.published_at > now - MAX_AGE,
        NewsArticle.published_at <= now)) for category in db.scalars(select(Category.id))}
    print(json.dumps(dict(checked_at=stamp(now), categories=counts, sources=sources), ensure_ascii=True))
