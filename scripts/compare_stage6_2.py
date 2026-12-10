"""Read-only comparison on real RSS cache: fixed time/data/preferences, quota off/on."""
import hashlib
import json

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp, utc_now
from app.profile.models import Category
from app.recommendations.ranking import category_weights
from app.recommendations.service import build_feed

now, config = utc_now(), get_settings().recommendations
selected = {"technology", "cars", "science"}
with SessionLocal() as db:
    rows = db.execute(select(NewsArticle, NewsSource.name).join(NewsSource).where(
        NewsSource.active, NewsArticle.published_at > now - MAX_AGE,
        NewsArticle.published_at <= now)).all()
    categories = [dict(category_id=c.id, category=c.label, likes_count=0, dislikes_count=0,
                       **category_weights(c.id in selected, 0, 0, config))
                  for c in db.scalars(select(Category).order_by(Category.id))]
results = {}
for label, variant in [("before", config.model_copy(update={"exploration_first_minimum": 0,
                                                          "exploration_minimum": 0})),
                       ("after", config)]:
    ordered = build_feed(categories, rows, {}, now, variant)
    results[label] = [dict(position=n, id=item["id"], category=item["category_id"],
        title=item["title"], source=item["source"], published_at=item["published_at"],
        score=item["ranking"]["score"], unexplored=item["ranking"]["unexplored_category"],
        exploration_promoted=item["ranking"]["exploration_promoted"],
        diversity_promoted=item["ranking"]["diversity_promoted"],
        reasons=item["ranking"]["explanations"])
        for n, item in enumerate(ordered[:20], 1)]
print(json.dumps(dict(computed_at=stamp(now), article_count=len(rows),
    selected_interests=sorted(selected), counters="zero for all categories",
    article_set_sha256=hashlib.sha256(json.dumps(sorted((a.id, a.category_id, stamp(a.published_at))
        for a, _ in rows)).encode()).hexdigest(), results=results), ensure_ascii=True))
