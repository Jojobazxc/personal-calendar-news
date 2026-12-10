import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE


def sync_sources(factory):
    sources = json.loads((Path(__file__).parent / "resources/sources.json").read_text("utf-8"))
    with factory() as db:
        ids = set()
        for source in sources:
            ids.add(source["id"])
            values = {
                key: source[key] for key in ["id", "name", "feed_url", "category_id", "active"]
            }
            existing = db.get(NewsSource, source["id"])
            if existing:
                if existing.feed_url != values["feed_url"]:
                    existing.etag = existing.last_modified = None
                for key, value in values.items():
                    setattr(existing, key, value)
            else:
                db.add(NewsSource(**values))
        for existing in db.scalars(select(NewsSource).where(NewsSource.id.not_in(ids))):
            existing.active = False
        db.commit()


def active_sources(factory):
    with factory() as db:
        return list(db.scalars(select(NewsSource).where(NewsSource.active).order_by(NewsSource.id)))


def cleanup(factory, now):
    with factory() as db:
        db.execute(delete(NewsArticle).where(NewsArticle.published_at <= now - MAX_AGE))
        db.commit()


def save_results(factory, results, now):
    # Source order is stable, independent of network completion order. Existing category/ID win.
    for source, articles, validators, error in sorted(results, key=lambda row: row[0].id):
        with factory() as db:
            stored = db.get(NewsSource, source.id)
            stored.last_attempt_at = source.last_attempt_at or now
            stored.last_error = error
            if not error:
                stored.last_success_at = now
                for key, value in validators.items():
                    if value is not None or articles is not None:
                        setattr(stored, key, value)
                for article in articles or []:
                    if now - MAX_AGE < article["published_at"] <= now:
                        db.execute(
                            insert(NewsArticle)
                            .values(
                                **article,
                                id=str(uuid4()),
                                source_id=source.id,
                                category_id=source.category_id,
                                fetched_at=now,
                            )
                            .on_conflict_do_update(
                                index_elements=["canonical_url"],
                                set_={"source_id": source.id},
                                # A replacement thematic feed of the same publisher may adopt
                                # an inactive feed's articles without changing their ID/category.
                                where=(NewsArticle.category_id == source.category_id)
                                & NewsArticle.source_id.in_(
                                    select(NewsSource.id).where(
                                        ~NewsSource.active, NewsSource.name == source.name
                                    )
                                ),
                            )
                        )
            db.commit()
    cleanup(factory, now)
