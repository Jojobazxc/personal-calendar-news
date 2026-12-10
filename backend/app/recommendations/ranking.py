from datetime import datetime

from app.news.normalize import MAX_AGE
from app.recommendations.config import RankingConfig


def category_weights(selected: bool, likes: int, dislikes: int, config: RankingConfig) -> dict:
    base = config.selected_base if selected else config.other_base
    adaptation = (
        config.adaptation_max * (likes - dislikes) / (likes + dislikes + config.adaptation_inertia)
    )
    preference = max(0.0, min(1.0, base + adaptation))
    return {
        "selected": selected,
        "base_weight": base,
        "adaptation": adaptation,
        "preference": preference,
        "indicator_percent": preference * config.score_scale,
        "influence": "positive" if adaptation > 0 else "negative" if adaptation < 0 else "neutral",
    }


def rate(
    published_at: datetime, now: datetime, weights: dict, config: RankingConfig
) -> dict | None:
    age = (now - published_at).total_seconds()
    if not 0 <= age < MAX_AGE.total_seconds():
        return None
    freshness = max(0.0, 1 - age / MAX_AGE.total_seconds())
    fresh_points = config.score_scale * config.freshness_weight * freshness
    preference_points = config.score_scale * config.preference_weight * weights["preference"]
    score = fresh_points + preference_points
    hours = age / 3600
    ago = (
        "меньше минуты"
        if age < 60
        else f"{int(age // 60)} мин."
        if age < 3600
        else f"{int(hours)} ч. {int(age % 3600 // 60)} мин."
    )
    explanations = [
        "Это одна из свежих публикаций."
        if freshness >= 0.75
        else f"Новость опубликована {ago} назад."
    ]
    if weights["selected"]:
        explanations.append("Эта категория входит в ваши интересы.")
    if weights["adaptation"] > 0:
        explanations.append("Учли ваши положительные оценки новостей этой категории.")
    elif weights["adaptation"] < 0:
        explanations.append("Ваши оценки снижают приоритет этой темы, но не исключают её из ленты.")
    return {
        **weights,
        "age_hours": hours,
        "freshness": freshness,
        "score": score,
        "freshness_points": fresh_points,
        "preference_points": preference_points,
        "display_score": round(score, 2),
        "display_freshness_points": round(fresh_points, 2),
        "display_preference_points": round(preference_points, 2),
        "diversity_promoted": False,
        "explanations": explanations,
    }
