from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.calendar.router import router as calendar_router
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.errors import register_error_handlers
from app.entertainment.catalog import RESOURCES
from app.entertainment.router import router as entertainment_router
from app.habits.router import router as habits_router
from app.news.router import router as news_router
from app.news.updater import NewsUpdater
from app.profile.router import router as profile_router
from app.recommendations.router import router as recommendations_router
from app.recommendations.snapshots import SnapshotStore


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        updater = NewsUpdater(SessionLocal, get_settings())
        app.state.news = updater
        try:
            await updater.start()
            yield
        finally:
            await updater.close()

    app = FastAPI(
        lifespan=lifespan,
        title=get_settings().app_name,
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
        redoc_url=None,
    )
    register_error_handlers(app)
    app.state.recommendations = SnapshotStore()
    app.include_router(recommendations_router)
    app.include_router(news_router)
    app.include_router(profile_router)
    app.include_router(habits_router)
    app.include_router(calendar_router)
    app.include_router(entertainment_router)
    app.mount(
        "/api/v1/entertainment/assets",
        StaticFiles(directory=RESOURCES / "tarot"),
        name="entertainment-assets",
    )

    @app.get("/api/v1/health", response_model=HealthResponse, tags=["health"])
    def health(db: Annotated[Session, Depends(get_db)]) -> HealthResponse:
        try:
            db.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="База данных недоступна") from exc
        return HealthResponse()

    return app


app = create_app()
