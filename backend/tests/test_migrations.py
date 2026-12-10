from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import get_settings


def test_migration_roundtrip(tmp_path, monkeypatch):
    path = tmp_path / "migrations.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    get_settings.cache_clear()
    # env.py reads settings independently for each Alembic invocation.
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        command.upgrade(config, "head")
        engine = create_engine(f"sqlite:///{path}")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0006"
            assert connection.scalar(text("SELECT count(*) FROM interest_categories")) == 9
        command.downgrade(config, "base")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM alembic_version")) == 0
        command.upgrade(config, "head")
        engine.dispose()
    finally:
        get_settings.cache_clear()


def test_upgrade_preserves_existing_profile(tmp_path, monkeypatch):
    path = tmp_path / "existing.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(f"sqlite:///{path}")
    identifier = str(uuid4())
    try:
        command.upgrade(config, "0002")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO profiles VALUES (:id, 'Existing', '2000-01-01', "
                    "'2026-01-01', '2026-01-01')"
                ),
                {"id": identifier},
            )
            connection.execute(
                text("INSERT INTO profile_interests VALUES (:id, 'science')"), {"id": identifier}
            )
        command.upgrade(config, "head")
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            assert (
                connection.scalar(
                    text("SELECT name FROM profiles WHERE id=:id"), {"id": identifier}
                )
                == "Existing"
            )
            assert connection.scalar(text("SELECT category_id FROM profile_interests")) == "science"
            assert connection.scalar(text("SELECT count(*) FROM habits")) == 0
    finally:
        engine.dispose()
        get_settings.cache_clear()


def test_entertainment_upgrade_preserves_habits_and_counters(tmp_path, monkeypatch):
    path = tmp_path / "habits.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(f"sqlite:///{path}")
    identifier, habit_id = str(uuid4()), str(uuid4())
    try:
        command.upgrade(config, "0003")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO profiles VALUES (:id, 'Existing', '2000-01-01', "
                    "'2026-01-01', '2026-01-01')"
                ),
                {"id": identifier},
            )
            connection.execute(
                text(
                    "INSERT INTO habits VALUES (:habit, :profile, 'Читать', NULL, "
                    "'2026-12-09', NULL, '2026-12-09', '2026-12-09')"
                ),
                {"habit": habit_id, "profile": identifier},
            )
            connection.execute(
                text("INSERT INTO habit_schedules VALUES (1, :id, '2026-12-09', 127)"),
                {"id": habit_id},
            )
            connection.execute(
                text("INSERT INTO habit_completions VALUES (:id, '2026-12-09', '2026-12-09')"),
                {"id": habit_id},
            )
            connection.execute(
                text("INSERT INTO habit_write_limits VALUES ('profile:keep', 1000, 59)")
            )
            tables = [
                "profiles",
                "habits",
                "habit_schedules",
                "habit_completions",
                "habit_write_limits",
            ]
            before = {
                table: connection.execute(text(f"SELECT * FROM {table}")).fetchall()
                for table in tables
            }
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            after = {
                table: connection.execute(text(f"SELECT * FROM {table}")).fetchall()
                for table in tables
            }
            assert before["profiles"] == [row[:5] for row in after["profiles"]]
            assert all(before[t] == after[t] for t in tables if t != "profiles")
            assert connection.scalar(text("SELECT count(*) FROM tarot_draws")) == 0
            assert connection.scalar(text("SELECT count(*) FROM dice_rolls")) == 0
    finally:
        engine.dispose()
        get_settings.cache_clear()
