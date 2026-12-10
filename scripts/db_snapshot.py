"""Read-only content fingerprints for Compose upgrade/persistence verification."""
import hashlib
import json
import sqlite3

connection = sqlite3.connect("file:/data/app.db?mode=ro", uri=True)
existing = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
result = {}
for table in ["profiles", "profile_interests", "habits", "habit_schedules", "habit_completions", "tarot_draws", "dice_rolls", "news_sources", "news_articles", "news_reactions", "category_preferences"]:
    if table not in existing:
        continue
    columns = "id, name, birth_date, created_at, updated_at" if table == "profiles" else "*"
    rows = sorted(connection.execute(f"SELECT {columns} FROM {table}").fetchall(), key=repr)
    result[table] = {"rows": len(rows), "sha256": hashlib.sha256(
        json.dumps(rows, ensure_ascii=True, sort_keys=True).encode()).hexdigest()}
result["migration"] = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
if "adaptation_epoch" in {row[1] for row in connection.execute("PRAGMA table_info(profiles)")}:
    rows = sorted(connection.execute("SELECT id, recommendations_revision, adaptation_epoch FROM profiles").fetchall())
    result["recommendation_versions"] = {"rows": len(rows), "sha256": hashlib.sha256(json.dumps(rows).encode()).hexdigest()}
print(json.dumps(result, sort_keys=True))
