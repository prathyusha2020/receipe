import sqlite3
from datetime import datetime, timezone

from models import Recipe

DB_PATH = "recipes.db"

SCHEMA = """\
CREATE TABLE IF NOT EXISTS recipes (
    url            TEXT PRIMARY KEY,
    source         TEXT NOT NULL,
    title          TEXT NOT NULL,
    date_published TEXT,
    payload        TEXT NOT NULL,
    fetched_at     TEXT NOT NULL
)"""


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute(SCHEMA)
    return conn


def save_recipe(conn: sqlite3.Connection, recipe: Recipe) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO recipes VALUES (?, ?, ?, ?, ?, ?)",
        (
            recipe.url,
            recipe.source,
            recipe.title,
            recipe.date_published,
            recipe.model_dump_json(),
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()


def load_recipes(conn: sqlite3.Connection) -> list[Recipe]:
    rows = conn.execute("SELECT payload FROM recipes ORDER BY source, title")
    return [Recipe.model_validate_json(payload) for (payload,) in rows]
