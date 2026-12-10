"""Read-only comparison: real cached RSS articles, one UTC time, simulated reaction scenarios.

Run inside backend; no profile, reaction or preference rows are written or reset.
The historical linear formula exists ONLY here as the requested comparison reference.
"""
import hashlib
import json

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp, utc_now
from app.profile.models import Category
from app.recommendations.ranking import category_weights, rate
from app.recommendations.service import build_feed

config = get_settings().recommendations
now = utc_now()
with SessionLocal() as db:
    rows = db.execute(select(NewsArticle, NewsSource.name).join(NewsSource)
        .where(NewsSource.active, NewsArticle.published_at > now - MAX_AGE,
               NewsArticle.published_at <= now)).all()
    categories = [(c.id, c.label) for c in db.scalars(select(Category).order_by(Category.id))]
if not rows:
    raise RuntimeError("Real current RSS cache is empty")
targets = {}
for article, _ in sorted(rows, key=lambda row: (row[0].published_at, row[0].id), reverse=True):
    if article.category_id in {"technology", "cars", "science"}:
        targets.setdefault(article.category_id, article)

scenarios = [
    ("baseline", {"technology"}, {}),
    ("selected_one_like", {"technology"}, {"technology": (1, 0)}),
    ("other_one_like", {"technology"}, {"cars": (1, 0)}),
    ("selected_then_other", {"technology"}, {"technology": (1, 0), "cars": (1, 0)}),
    ("then_third_category", {"technology"}, {"technology": (1, 0), "cars": (1, 0), "science": (1, 0)}),
    *[(f"selected_{n}_likes", {"technology"}, {"technology": (n, 0)}) for n in [3, 5, 10, 20]],
    ("mixed_5_likes_2_dislikes", {"technology"}, {"technology": (5, 2)}),
    ("equal_5_and_5", {"technology"}, {"technology": (5, 5)}),
    ("like_changed_to_dislike", {"technology"}, {"technology": (0, 1)}),
    ("reaction_removed", {"technology"}, {}),
    ("interests_changed_counts_preserved", {"cars"}, {"technology": (1, 0), "cars": (1, 0)}),
    ("reset_interests_preserved", {"cars"}, {}),
    ("no_interests_no_reactions", set(), {}),
]

results = []
baselines = {}
for name, selected, counters in scenarios:
    models = {}
    for model in ["linear_reference", "inertia"]:
        weights = []
        for identifier, label in categories:
            likes, dislikes = counters.get(identifier, (0, 0))
            values = category_weights(identifier in selected, likes, dislikes, config)
            if model == "linear_reference":
                a = max(-0.5, min(0.5, 0.1 * (likes - dislikes)))
                p = max(0, min(1, values["base_weight"] + a))
                values.update(adaptation=a, preference=p, indicator_percent=p * 100,
                              influence="positive" if a > 0 else "negative" if a < 0 else "neutral")
            weights.append(dict(category_id=identifier, category=label, likes_count=likes,
                                dislikes_count=dislikes, **values))
        ordered = build_feed(weights, rows, {}, now, config)
        positions = {item["id"]: index for index, item in enumerate(ordered, 1)}
        first = [dict(position=i, id=item["id"], category=item["category_id"], title=item["title"],
                      score=item["ranking"]["score"]) for i, item in enumerate(ordered[:12], 1)]
        ids = [item["id"] for item in first]
        if name == "baseline":
            baselines[model] = ids
        baseline = baselines[model]
        models[model] = {
            "first12": first,
            "new_first12_members_vs_baseline": len(set(ids) - set(baseline)),
            "first12_position_changes_vs_baseline": sum(a != b for a, b in zip(ids, baseline)),
            "target_articles": [dict(id=a.id, title=a.title,
                position=positions.get(a.id), **rate(a.published_at, now,
                    next(w for w in weights if w["category_id"] == category), config))
                for category, a in targets.items()],
            "weights": weights,
        }
    results.append(dict(scenario=name, selected_interests=sorted(selected), counters=counters,
                        models=models))
dataset = sorted((a.id, a.category_id, stamp(a.published_at), a.title) for a, _ in rows)
print(json.dumps(dict(computed_at=stamp(now), article_count=len(rows),
    article_set_sha256=hashlib.sha256(json.dumps(dataset, ensure_ascii=True).encode()).hexdigest(),
    scenarios=results), ensure_ascii=True))
