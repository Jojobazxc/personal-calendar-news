from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.news.schemas import ArticleView, FeedState


class ReactionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reaction: Literal["like", "dislike"] | None


class ReactionResponse(ReactionInput):
    news_id: str
    adaptation_epoch: int


class PreferenceView(BaseModel):
    category_id: str
    category: str
    likes_count: int
    dislikes_count: int
    selected: bool
    base_weight: float
    adaptation: float
    preference: float
    indicator_percent: float
    influence: Literal["positive", "negative", "neutral"]


class RankingView(PreferenceView):
    age_hours: float
    freshness: float
    score: float
    freshness_points: float
    preference_points: float
    display_score: float
    display_freshness_points: float
    display_preference_points: float
    diversity_promoted: bool
    explanations: list[str]
    unexplored_category: bool = False
    exploration_promoted: bool = False


class RecommendationArticle(ArticleView):
    reaction: Literal["like", "dislike"] | None
    ranking: RankingView


class RecommendationFeed(BaseModel):
    items: list[RecommendationArticle]
    next_cursor: str | None
    computed_at: str
    adaptation_epoch: int
    state: FeedState
    snapshot_id: str
    valid_for_ms: float
    through: int
    allowed_ids: list[str]
    refresh_required: bool


class CategoryHighlight(BaseModel):
    category_id: str
    category: str
    icon: str
    explanation: str


class PreferencesResponse(BaseModel):
    categories: list[PreferenceView]
    adaptation_epoch: int
    highlights: list[CategoryHighlight]
    summary: str
    equal_priority_note: str | None
