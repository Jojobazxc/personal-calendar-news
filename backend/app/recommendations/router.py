from time import time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.core.rate_limit import limit_writes
from app.core.security import check_csrf, client_ip
from app.news.dependencies import Current, Database, news_limit
from app.news.models import NewsArticle, NewsSource
from app.news.normalize import MAX_AGE, stamp, utc_now
from app.news.status import state
from app.profile.models import Profile
from app.recommendations import service
from app.recommendations.models import NewsReaction
from app.recommendations.schemas import (
    PreferencesResponse,
    ReactionInput,
    ReactionResponse,
    RecommendationFeed,
)
from app.recommendations.snapshots import stale

router = APIRouter(prefix="/api/v1/recommendations", tags=["recommendations"])


def write_limit(operation):
    def check(request: Request, response: Response, db: Database, profile: Current):
        check_csrf(request)
        response.headers["Cache-Control"] = "private, no-store"
        settings = get_settings()
        limit_writes(
            db,
            operation=operation,
            profile_id=profile.id,
            ip=client_ip(request),
            profile_limit=getattr(settings, f"{operation}_profile_rate_limit"),
            ip_limit=getattr(settings, f"{operation}_ip_rate_limit"),
            window=60,
            now=int(time()),
        )

    return check


@router.get("/feed", response_model=RecommendationFeed, dependencies=[Depends(news_limit("read"))])
def feed(
    request: Request,
    response: Response,
    db: Database,
    profile: Current,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    profile_id = profile.id
    settings = get_settings()
    now = utc_now()
    service.read_transaction(db)
    categories, rows, reactions, fingerprint = service.inputs(
        db, profile_id, now, settings.recommendations
    )
    store = request.app.state.recommendations
    if cursor:
        snapshot, offset = store.resolve(cursor, profile_id, fingerprint, now)
    else:
        items = service.build_feed(categories, rows, reactions, now, settings.recommendations)
        revision = db.scalar(
            select(Profile.recommendations_revision).where(Profile.id == profile_id)
        )
        snapshot = store.create(profile_id, fingerprint, now, items, settings, revision)
        offset = 0
    allowed, truncated, lease = service.snapshot_view(snapshot, rows, now, settings.recommendations)
    page = [(index, item) for index, item in allowed if index >= offset][:limit]
    end = page[-1][0] + 1 if page else offset
    return {
        "items": [{**item, "reaction": reactions.get(item["id"])} for _, item in page],
        "computed_at": stamp(snapshot.computed_at),
        "adaptation_epoch": db.scalar(
            select(Profile.adaptation_epoch).where(Profile.id == profile_id)
        ),
        "next_cursor": store.cursor(snapshot, end) if any(i >= end for i, _ in allowed) else None,
        "state": state(db, request.app.state.news, now),
        "snapshot_id": snapshot.token,
        "valid_for_ms": lease,
        "through": end,
        "allowed_ids": [item["id"] for i, item in allowed if i < end],
        "refresh_required": truncated,
    }


@router.get("/status", dependencies=[Depends(news_limit("read"))])
def selection_status(
    request: Request,
    response: Response,
    db: Database,
    profile: Current,
    snapshot_id: Annotated[UUID, Query()],
    through: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    response.headers["Cache-Control"] = "private, no-store"
    now, profile_id = utc_now(), profile.id
    settings = get_settings()
    service.read_transaction(db)
    _, rows, reactions, fingerprint = service.inputs(db, profile_id, now, settings.recommendations)
    common = {
        "state": state(db, request.app.state.news, now),
        "snapshot_id": str(snapshot_id),
        "adaptation_epoch": db.scalar(
            select(Profile.adaptation_epoch).where(Profile.id == profile_id)
        ),
    }
    try:
        snapshot = request.app.state.recommendations.inspect(str(snapshot_id), profile_id)
        if snapshot.fingerprint != fingerprint:
            raise stale()
    except HTTPException:
        return {
            **common,
            "allowed_ids": [],
            "reactions": {},
            "valid_for_ms": 60000,
            "refresh_required": True,
            "cursor_expired": True,
            "update_available": True,
        }
    allowed, truncated, lease = service.snapshot_view(snapshot, rows, now, settings.recommendations)
    visible = [item["id"] for index, item in allowed if index < through]
    revision = db.scalar(select(Profile.recommendations_revision).where(Profile.id == profile_id))
    return {
        **common,
        "allowed_ids": visible,
        "reactions": {identifier: reactions.get(identifier) for identifier in visible},
        "valid_for_ms": lease,
        "cursor_expired": snapshot.expires_at <= now,
        "refresh_required": truncated or snapshot.expires_at <= now,
        "update_available": revision != snapshot.revision
        or any(a.fetched_at > snapshot.computed_at for a, _ in rows)
        or len(allowed) != len(snapshot.items),
    }


@router.get(
    "/preferences", response_model=PreferencesResponse, dependencies=[Depends(news_limit("read"))]
)
def preferences(response: Response, db: Database, profile: Current):
    response.headers["Cache-Control"] = "private, no-store"
    profile_id = profile.id
    service.read_transaction(db)
    categories = service.preferences(db, profile_id, get_settings().recommendations)
    return {
        "categories": categories,
        **service.personalization(categories, get_settings().recommendations),
        "adaptation_epoch": db.scalar(
            select(Profile.adaptation_epoch).where(Profile.id == profile_id)
        ),
    }


@router.put(
    "/reactions/{news_id}",
    response_model=ReactionResponse,
    dependencies=[Depends(write_limit("reaction"))],
)
def react(
    news_id: UUID,
    payload: ReactionInput,
    db: Database,
    profile: Current,
    x_adaptation_epoch: Annotated[int | None, Header(ge=0)] = None,
):
    return service.react(
        db, profile.id, str(news_id), payload.reaction, utc_now(), x_adaptation_epoch
    )


@router.post("/reset", dependencies=[Depends(write_limit("adaptation_reset"))])
def reset(
    db: Database, profile: Current, x_adaptation_epoch: Annotated[int | None, Header(ge=0)] = None
):
    return service.reset(db, profile.id, x_adaptation_epoch)


@router.get(
    "/reactions/{news_id}",
    response_model=ReactionResponse,
    dependencies=[Depends(news_limit("read"))],
)
def reaction_state(news_id: UUID, db: Database, profile: Current, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    identifier, profile_id = str(news_id), profile.id
    service.read_transaction(db)

    now = utc_now()
    available = db.scalar(
        select(NewsArticle.id)
        .join(NewsSource)
        .where(
            NewsArticle.id == identifier,
            NewsSource.active,
            NewsArticle.published_at > now - MAX_AGE,
            NewsArticle.published_at <= now,
        )
    )
    if available is None:
        raise HTTPException(410, "Новость больше недоступна. Обновите подборку.")
    row = db.get(NewsReaction, (profile_id, identifier))
    return {
        "news_id": identifier,
        "reaction": row.reaction if row else None,
        "adaptation_epoch": db.scalar(
            select(Profile.adaptation_epoch).where(Profile.id == profile_id)
        ),
    }
