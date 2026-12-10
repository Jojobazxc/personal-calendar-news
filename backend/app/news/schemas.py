from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SourceState(BaseModel):
    id: str
    name: str
    category_id: str
    has_error: bool
    last_attempt_at: datetime | None
    last_success_at: datetime | None


class FeedState(BaseModel):
    status: Literal["loading", "available", "partial", "unavailable", "empty"]
    updating: bool
    total: int
    source_count: int
    failed_sources: int
    last_success_at: datetime | None
    last_received_at: datetime | None
    can_refresh: bool
    retry_after: int
    poll_after_seconds: int
    sources: list[SourceState]


class ArticleView(BaseModel):
    id: str
    title: str
    url: str
    source: str
    category_id: str
    category: str
    published_at: datetime


class FeedResponse(BaseModel):
    items: list[ArticleView]
    next_cursor: str | None
    state: FeedState


class RefreshResponse(BaseModel):
    started: bool
    updating: bool
