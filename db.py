"""SQLite schema and helpers for the SensCritique scraper.

Schema (Phase 1):
    users  (id, username UNIQUE, followers)
    movies (id, user_id -> users.id, title, year)

The DB lives in a single file (default: senscritique.db at repo root).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).parent / "senscritique.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    username  TEXT    NOT NULL UNIQUE,
    followers INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS movies (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title   TEXT    NOT NULL,
    year    INTEGER
);

CREATE INDEX IF NOT EXISTS idx_movies_user_id ON movies(user_id);
CREATE INDEX IF NOT EXISTS idx_movies_title_year ON movies(title, year);
"""


def get_conn(path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys ON and Row row_factory."""
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: Path = DEFAULT_DB_PATH) -> None:
    """Create tables and indexes if they don't exist."""
    with get_conn(path) as conn:
        conn.executescript(SCHEMA)


def upsert_user(conn: sqlite3.Connection, username: str, followers: int) -> int:
    """Insert a user or update followers if the username already exists.

    Returns the user's id.
    """
    conn.execute(
        """
        INSERT INTO users (username, followers) VALUES (?, ?)
        ON CONFLICT(username) DO UPDATE SET followers = excluded.followers
        """,
        (username, followers),
    )
    row = conn.execute(
        "SELECT id FROM users WHERE username = ?", (username,)
    ).fetchone()
    return row["id"]


def replace_user_movies(
    conn: sqlite3.Connection, user_id: int, films: list[tuple[str, int | None]]
) -> None:
    """Replace this user's movie rows with the given (title, year) list.

    We delete-then-insert so re-running the scraper produces an idempotent state
    (no duplicates piling up across runs).
    """
    conn.execute("DELETE FROM movies WHERE user_id = ?", (user_id,))
    conn.executemany(
        "INSERT INTO movies (user_id, title, year) VALUES (?, ?, ?)",
        [(user_id, title, year) for title, year in films],
    )


def count_rows(conn: sqlite3.Connection) -> tuple[int, int]:
    """Return (users_count, movies_count) for quick verification."""
    users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    movies = conn.execute("SELECT COUNT(*) AS c FROM movies").fetchone()["c"]
    return users, movies
