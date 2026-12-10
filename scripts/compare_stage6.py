"""QA-only controlled comparison on real cached articles, using real mutation endpoints.

Run inside the journal-qa backend. One fixed UTC instant and one article set for all cases.
No external requests; all HTTP traffic stays on the local API. Creates a dedicated QA profile.
"""
import hashlib
import json

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.news.normalize import stamp, utc_now
from app.recommendations.models import NewsReaction
from app.recommendations.service import build_feed, inputs, preferences

settings = get_settings()
headers = {"Origin": "http://localhost:18080", "X-Journal-Request": "1"}
now = utc_now()
results = []
with httpx.Client(base_url="http://127.0.0.1:8000/api/v1", headers=headers, timeout=10) as client:
    response = client.post("/profile", json={"name": "QA stage6 controlled comparison",
        "birth_date": "2000-01-01", "interests": []})
    response.raise_for_status()
    profile_id = client.cookies.get(settings.cookie_name)
    with SessionLocal() as db:
        _, rows, _, _ = inputs(db, profile_id, now, settings.recommendations)
        targets = [a.id for a, _ in rows if a.category_id == "cars"]
        targets.sort(key=lambda identifier: next(a.published_at for a, _ in rows if a.id == identifier), reverse=True)
        targets = targets[:3]
        if len(targets) < 3:
            raise RuntimeError("QA comparison requires three real car articles")

    def capture(label):
        with SessionLocal() as db:
            categories = preferences(db, profile_id, settings.recommendations)
            reactions = dict(db.execute(select(NewsReaction.news_id, NewsReaction.reaction).where(
                NewsReaction.profile_id == profile_id)).all())
            ordered = build_feed(categories, rows, reactions, now, settings.recommendations)
        positions = {item["id"]: position for position, item in enumerate(ordered, 1)}
        chosen = {item["id"]: item for item in ordered}
        # Target can be outside the diversified sequence: calculate its score from the same inputs.
        from app.recommendations.ranking import rate
        category = next(c for c in categories if c["category_id"] == "cars")
        sample = []
        for identifier in targets:
            article = next(a for a, _ in rows if a.id == identifier)
            ranking = chosen[identifier]["ranking"] if identifier in chosen else rate(article.published_at, now, category, settings.recommendations)
            sample.append(dict(id=identifier, title=article.title, position=positions.get(identifier),
                               score=ranking["score"], display_score=ranking["display_score"],
                               freshness=ranking["freshness"], base=ranking["base_weight"],
                               adaptation=ranking["adaptation"], preference=ranking["preference"]))
        results.append(dict(scenario=label, targets=sample, category=category,
            first_eight=[dict(position=i, id=a["id"], title=a["title"], category=a["category"],
                              score=a["ranking"]["display_score"], diversity=a["ranking"]["diversity_promoted"])
                         for i, a in enumerate(ordered[:8], 1)]))

    capture("no_interests")
    client.put("/profile", json={"name": "QA stage6 controlled comparison",
        "birth_date": "2000-01-01", "interests": ["cars"]}).raise_for_status()
    capture("cars_selected")
    for identifier in targets:
        client.put(f"/recommendations/reactions/{identifier}", json={"reaction": "like"},
                   headers={"X-Adaptation-Epoch": "0"}).raise_for_status()
    capture("three_likes")
    for identifier in targets:
        client.put(f"/recommendations/reactions/{identifier}", json={"reaction": "dislike"},
                   headers={"X-Adaptation-Epoch": "0"}).raise_for_status()
    capture("changed_to_three_dislikes")
    client.post("/recommendations/reset", headers={"X-Adaptation-Epoch": "0"}).raise_for_status()
    capture("reset_interests_preserved")
    # Leave a real current reaction for the subsequent persistence verification.
    client.put(f"/recommendations/reactions/{targets[0]}", json={"reaction": "like"},
               headers={"X-Adaptation-Epoch": "1"}).raise_for_status()

print(json.dumps(dict(computed_at=stamp(now), article_count=len(rows),
    article_set_sha256=hashlib.sha256(json.dumps(sorted((a.id, stamp(a.published_at), a.category_id)
        for a, _ in rows)).encode()).hexdigest(), scenarios=results), ensure_ascii=True))
