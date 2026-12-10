import base64
import json
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import and_, or_, select

from app.core.security import check_csrf
from app.news.dependencies import Current, Database, news_limit
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp, utc_now
from app.news.schemas import FeedResponse, FeedState, RefreshResponse
from app.news.status import state
from app.profile.models import Category

router = APIRouter(prefix="/api/v1/news", tags=["news"])


@router.get("/status", response_model=FeedState, dependencies=[Depends(news_limit("read"))])
def news_status(request: Request, response: Response, db: Database, profile: Current):
    response.headers["Cache-Control"] = "private, no-store"
    return state(db, request.app.state.news, utc_now())


@router.get("/feed", response_model=FeedResponse, dependencies=[Depends(news_limit("read"))])
def feed(
    request: Request,
    response: Response,
    db: Database,
    profile: Current,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
):
    response.headers["Cache-Control"] = "no-store"
    now = utc_now()
    snapshot = now
    query = (
        select(NewsArticle, NewsSource.name, Category.label)
        .join(NewsSource, NewsArticle.source_id == NewsSource.id)
        .join(Category, NewsArticle.category_id == Category.id)
        .where(
            NewsSource.active,
            NewsArticle.published_at > now - MAX_AGE,
            NewsArticle.published_at <= now,
        )
    )
    if cursor:
        try:
            data = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
            snapshot = datetime.fromisoformat(data["snapshot"])
            published = datetime.fromisoformat(data["published"])
            identifier = str(UUID(data["id"]))
            if snapshot.tzinfo or published.tzinfo or snapshot > now or published > snapshot:
                raise ValueError("invalid_cursor")
        except (ValueError, TypeError, KeyError, UnicodeError, AttributeError) as exc:
            raise HTTPException(422, "Некорректный указатель страницы.") from exc
        query = query.where(
            or_(
                NewsArticle.published_at < published,
                and_(NewsArticle.published_at == published, NewsArticle.id < identifier),
            )
        )
    rows = db.execute(
        query.where(NewsArticle.fetched_at <= snapshot, NewsArticle.published_at <= snapshot)
        .order_by(NewsArticle.published_at.desc(), NewsArticle.id.desc())
        .limit(limit + 1)
    ).all()
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1][0]
        next_cursor = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "snapshot": snapshot.isoformat(),
                        "published": last.published_at.isoformat(),
                        "id": last.id,
                    }
                ).encode()
            )
            .decode()
            .rstrip("=")
        )
    return {
        "items": [
            {
                "id": a.id,
                "title": a.title,
                "url": a.url,
                "source": source,
                "category_id": a.category_id,
                "category": category,
                "published_at": stamp(a.published_at),
            }
            for a, source, category in rows[:limit]
        ],
        "next_cursor": next_cursor,
        "state": state(db, request.app.state.news, now),
    }


@router.post(
    "/refresh",
    status_code=202,
    response_model=RefreshResponse,
    dependencies=[Depends(check_csrf), Depends(news_limit("refresh"))],
)
async def refresh(request: Request, response: Response, profile: Current):
    started = await request.app.state.news.trigger(manual=True)
    response.headers["Cache-Control"] = "no-store"
    return {"started": started, "updating": request.app.state.news.running}
