import hashlib
import json
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import delete, select, text, update

from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp
from app.profile.models import Category, Profile, ProfileInterest
from app.recommendations.models import CategoryPreference, NewsReaction
from app.recommendations.ranking import category_weights, rate
from app.recommendations.sequence import select_sequence, valid_prefix


def preferences(db, profile_id, config):
    selected = set(
        db.scalars(
            select(ProfileInterest.category_id).where(ProfileInterest.profile_id == profile_id)
        )
    )
    counts = {
        row.category_id: row
        for row in db.scalars(
            select(CategoryPreference).where(CategoryPreference.profile_id == profile_id)
        )
    }
    result = []
    for category in db.scalars(select(Category).order_by(Category.id)):
        row = counts.get(category.id)
        likes, dislikes = (row.likes_count, row.dislikes_count) if row else (0, 0)
        result.append(
            {
                "category_id": category.id,
                "category": category.label,
                "likes_count": likes,
                "dislikes_count": dislikes,
                **category_weights(category.id in selected, likes, dislikes, config),
            }
        )
    return result


def inputs(db, profile_id, now, config):
    categories = preferences(db, profile_id, config)
    epoch = db.scalar(select(Profile.adaptation_epoch).where(Profile.id == profile_id))
    rows = db.execute(
        select(NewsArticle, NewsSource.name)
        .join(NewsSource, NewsSource.id == NewsArticle.source_id)
        .where(
            NewsSource.active,
            NewsArticle.published_at > now - MAX_AGE,
            NewsArticle.published_at <= now,
        )
        .order_by(NewsArticle.id)
    ).all()
    reactions = dict(
        db.execute(
            select(NewsReaction.news_id, NewsReaction.reaction)
            .join(NewsArticle, NewsArticle.id == NewsReaction.news_id)
            .where(
                NewsReaction.profile_id == profile_id,
                NewsArticle.published_at > now - MAX_AGE,
                NewsArticle.published_at <= now,
            )
        ).all()
    )
    # New publications do not disrupt a fixed selection. A user mutation always
    # changes revision; snapshot article availability is checked separately.
    data = [
        epoch,
        sorted(c["category_id"] for c in categories if c["selected"]),
        config.model_dump(),
    ]
    fingerprint = hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()
    return categories, rows, reactions, fingerprint


def personalization(categories, config):
    """Only preferences above the neutral baseline qualify; ties are not ranks."""
    icons = {
        "technology": "⌘",
        "cars": "◉",
        "science": "⚛",
        "sport": "⚑",
        "sports": "⚑",
        "economy": "▥",
        "culture": "♫",
        "travel": "⌁",
        "society": "◎",
        "health": "♡",
    }
    candidates = sorted(
        (c for c in categories if c["preference"] > config.other_base),
        key=lambda c: (-c["preference"], c["category_id"]),
    )
    has_reactions = any(c["likes_count"] or c["dislikes_count"] for c in categories)
    highlights = []
    for c in candidates[:3]:
        reasons = []
        if c["selected"]:
            reasons.append("Вы выбрали эту тему в интересах.")
        if c["adaptation"] > 0:
            reasons.append("Учли ваши положительные оценки.")
        highlights.append(
            {
                "category_id": c["category_id"],
                "category": c["category"],
                "icon": icons.get(c["category_id"], "◇"),
                "explanation": " ".join(reasons),
            }
        )
    selected = any(c["selected"] for c in categories)
    summary = (
        "Подборка пока основывается на выбранных интересах. Реакции помогут постепенно уточнить её."
        if not has_reactions and selected
        else "Выберите интересы или отмечайте новости — здесь появятся ваши приоритетные темы."
        if not has_reactions
        else "Пока нет выраженных приоритетов. Продолжайте отмечать интересные вам публикации."
        if not highlights
        else "Эти темы сейчас имеют повышенный приоритет. Ваши оценки постепенно уточняют подборку."
    )
    tied = len(candidates) > 3 and candidates[2]["preference"] == candidates[3]["preference"]
    return {
        "highlights": highlights,
        "summary": summary,
        "equal_priority_note": "Есть и другие темы с таким же приоритетом; показаны до трёх."
        if tied
        else None,
    }


def snapshot_view(snapshot, rows, now, config):
    current = {
        a.id: (a.title, a.url, source, a.category_id, stamp(a.published_at)) for a, source in rows
    }
    available = {
        item["id"]
        for item in snapshot.items
        if current.get(item["id"])
        == (item["title"], item["url"], item["source"], item["category_id"], item["published_at"])
    }
    valid, truncated = valid_prefix(snapshot.items, available, config.max_category_run)
    # A bounded lease confirms both freshness and source eligibility, without reranking.
    timestamps = {a.id: a.published_at for a, _ in rows}
    lease = min(
        [
            60000,
            *[(timestamps[item["id"]] + MAX_AGE - now).total_seconds() * 1000 for _, item in valid],
        ]
    )
    return valid, truncated or bool(snapshot.items and not valid), max(0, lease)


def build_feed(categories, rows, reactions, now, config):
    weights = {c["category_id"]: c for c in categories}
    articles = []
    for article, source in rows:
        category = weights[article.category_id]
        ranking = rate(article.published_at, now, category, config)
        if ranking is None:
            continue
        articles.append(
            {
                "id": article.id,
                "title": article.title,
                "url": article.url,
                "source": source,
                "category_id": article.category_id,
                "category": category["category"],
                "published_at": stamp(article.published_at),
                "reaction": reactions.get(article.id),
                "ranking": ranking,
                "_published": article.published_at,
            }
        )
    articles.sort(key=lambda item: item["id"])
    articles.sort(key=lambda item: item["_published"], reverse=True)
    articles.sort(key=lambda item: item["ranking"]["score"], reverse=True)
    for article in articles:
        del article["_published"]
    unexplored = {
        c["category_id"]
        for c in categories
        if not c["selected"] and c["likes_count"] == c["dislikes_count"] == 0
    }
    return select_sequence(articles, unexplored, config)


def read_transaction(db):
    # Explicit SQLite read snapshot: all batches observe the same committed input version.
    db.commit()
    db.execute(text("BEGIN"))


def react(
    db,
    profile_id: str,
    news_id: str,
    desired: str | None,
    now: datetime,
    expected_epoch: int | None = None,
):
    # BEGIN IMMEDIATE is acquired by the shared write limiter before this function.
    epoch = db.scalar(select(Profile.adaptation_epoch).where(Profile.id == profile_id))
    if expected_epoch is not None and epoch != expected_epoch:
        raise HTTPException(409, "Адаптация была сброшена. Обновите состояние реакций.")
    article = db.scalar(
        select(NewsArticle)
        .join(NewsSource)
        .where(
            NewsArticle.id == news_id,
            NewsSource.active,
            NewsArticle.published_at > now - MAX_AGE,
            NewsArticle.published_at <= now,
        )
    )
    if article is None:
        raise HTTPException(410, "Новость удалена, устарела или недоступна. Обновите подборку.")
    current = db.get(NewsReaction, (profile_id, news_id))
    previous = current.reaction if current else None
    if previous == desired:
        db.commit()
        return {"news_id": news_id, "reaction": desired, "adaptation_epoch": epoch}
    counters = db.get(CategoryPreference, (profile_id, article.category_id))
    if counters is None:
        counters = CategoryPreference(
            profile_id=profile_id,
            category_id=article.category_id,
            likes_count=0,
            dislikes_count=0,
            updated_at=now,
        )
        db.add(counters)
    counters.likes_count += int(desired == "like") - int(previous == "like")
    counters.dislikes_count += int(desired == "dislike") - int(previous == "dislike")
    counters.updated_at = now
    if desired is None:
        db.delete(current)
    elif current:
        current.reaction = desired
        current.updated_at = now
    else:
        db.add(
            NewsReaction(
                profile_id=profile_id,
                news_id=news_id,
                reaction=desired,
                created_at=now,
                updated_at=now,
            )
        )
    db.execute(
        update(Profile)
        .where(Profile.id == profile_id)
        .values(recommendations_revision=Profile.recommendations_revision + 1)
    )
    db.commit()
    return {"news_id": news_id, "reaction": desired, "adaptation_epoch": epoch}


def reset(db, profile_id, expected_epoch=None):
    epoch = db.scalar(select(Profile.adaptation_epoch).where(Profile.id == profile_id))
    if expected_epoch is not None and expected_epoch != epoch:
        db.commit()
        return {"adaptation_epoch": epoch}
    db.execute(delete(NewsReaction).where(NewsReaction.profile_id == profile_id))
    db.execute(delete(CategoryPreference).where(CategoryPreference.profile_id == profile_id))
    db.execute(
        update(Profile)
        .where(Profile.id == profile_id)
        .values(
            recommendations_revision=Profile.recommendations_revision + 1,
            adaptation_epoch=Profile.adaptation_epoch + 1,
        )
    )
    db.commit()
    return {"adaptation_epoch": epoch + 1}
