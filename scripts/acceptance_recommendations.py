"""Read-only, fixed-input comparison on the actual RSS cache; no profile mutations."""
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
with SessionLocal() as db:
    rows = db.execute(select(NewsArticle, NewsSource.name).join(NewsSource).where(
        NewsSource.active, NewsArticle.published_at > now - MAX_AGE,
        NewsArticle.published_at <= now)).all()
    catalog = [(c.id, c.label) for c in db.scalars(select(Category).order_by(Category.id))]


def build(selected, counts, variant=config):
    categories = [dict(category_id=key, category=label,
        likes_count=counts.get(key, (0, 0))[0], dislikes_count=counts.get(key, (0, 0))[1],
        **category_weights(key in selected, *counts.get(key, (0, 0)), variant))
        for key, label in catalog]
    feed = build_feed(categories, rows, {}, now, variant)
    return dict(categories=categories, sequence=[dict(position=i, id=a['id'], title=a['title'],
        url=a['url'], category=a['category_id'], score=a['ranking']['score'],
        exploration=a['ranking']['exploration_promoted'], diversity=a['ranking']['diversity_promoted'],
        unexplored=a['ranking']['unexplored_category'], explanations=a['ranking']['explanations'])
        for i, a in enumerate(feed, 1)])


selected = {'technology', 'science'}
scenarios = {'baseline': build(selected, {}), 'no_interests': build(set(), {})}
for n in [1, 3, 5, 10, 20]:
    scenarios[f'likes_{n}'] = build(selected, {'technology': (n, 0)})
scenarios.update({
    'one_other_category': build(selected, {'cars': (1, 0)}),
    'two_categories': build(selected, {'technology': (1, 0), 'cars': (1, 0)}),
    'mixed': build(selected, {'technology': (3, 2)}),
    'like_to_dislike': build(selected, {'technology': (0, 1)}),
    'remove': build(selected, {}),
    'changed_interests': build({'cars', 'travel'}, {'technology': (3, 0)}),
    'reset': build(selected, {}),
    'without_exploration': build(selected, {}, config.model_copy(update={
        'exploration_first_minimum': 0, 'exploration_minimum': 0})),
})
baseline = scenarios['baseline']['sequence']
metrics = {}
for label, data in scenarios.items():
    seq = data['sequence']
    ids = [a['id'] for a in seq[:12]]
    old = [a['id'] for a in baseline[:12]]
    metrics[label] = dict(top12_new=len(set(ids)-set(old)),
        top12_changed_positions=sum(a != b for a, b in zip(ids, old)),
        unexplored10=sum(a['unexplored'] for a in seq[:10]),
        unexplored20=sum(a['unexplored'] for a in seq[:20]), length=len(seq))
    for i in range(3, len(seq)):
        assert len({a['category'] for a in seq[i-3:i+1]}) > 1
    assert len({a['id'] for a in seq}) == len(seq)
print(json.dumps(dict(computed_at=stamp(now), real_articles=len(rows),
    dataset_sha256=hashlib.sha256(json.dumps(sorted((a.id, a.category_id, stamp(a.published_at))
        for a, _ in rows)).encode()).hexdigest(), selected=sorted(selected),
    metrics=metrics, scenarios=scenarios), ensure_ascii=True))
