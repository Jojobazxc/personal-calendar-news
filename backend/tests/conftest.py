import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.profile.catalog import CATEGORIES
from app.profile.models import Category


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PROFILE_RATE_LIMIT", "100")
    monkeypatch.setenv("NEWS_ENABLED", "false")
    get_settings.cache_clear()
    engine = build_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(Category(id=key, label=label) for key, label in CATEGORIES.items())
        session.commit()
    app = create_app()

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    with TestClient(app) as client:
        yield client
    engine.dispose()
    get_settings.cache_clear()
