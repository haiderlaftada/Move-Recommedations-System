"""
Interaction tracking: store and read what each user did with each movie.

Storage is a single SQLite file (Python's built-in sqlite3, no server).
Only an opaque user id is stored - no names, emails or other personal data.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass

from src import config

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS interactions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          TEXT    NOT NULL CHECK (length(user_id) BETWEEN 1 AND 64),
    movie_id         INTEGER NOT NULL,
    interaction_type TEXT    NOT NULL CHECK (interaction_type IN
                         ({", ".join(repr(t) for t in config.INTERACTION_WEIGHTS)})),
    created_at       REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_interactions_user_time
    ON interactions (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_interactions_user_movie_type
    ON interactions (user_id, movie_id, interaction_type);

CREATE TABLE IF NOT EXISTS user_genres (
    user_id TEXT NOT NULL,
    genre   TEXT NOT NULL,
    PRIMARY KEY (user_id, genre)
);
"""


@dataclass(frozen=True)
class Interaction:
    user_id: str
    movie_id: int
    interaction_type: str
    created_at: float  # unix timestamp, seconds


def connect(db_path: str = config.INTERACTIONS_DB_PATH) -> sqlite3.Connection:
    """Open the database and create the tables if they do not exist yet."""
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def _clean_user_id(user_id: str) -> str:
    user_id = (user_id or "").strip()
    if not 1 <= len(user_id) <= 64:
        raise ValueError("user_id must be 1 to 64 characters")
    return user_id


def record_interaction(
    conn: sqlite3.Connection,
    user_id: str,
    movie_id: int,
    interaction_type: str,
    now: float | None = None,
) -> bool:
    """
    Save one interaction. Returns True if it was stored, False if it was
    ignored as a duplicate (same user, movie and type within
    DUPLICATE_WINDOW_SECONDS). Raises ValueError for invalid input.
    """
    user_id = _clean_user_id(user_id)
    if interaction_type not in config.INTERACTION_WEIGHTS:
        raise ValueError(f"unknown interaction type: {interaction_type!r}")
    try:
        movie_id = int(movie_id)
    except (TypeError, ValueError):
        raise ValueError(f"invalid movie_id: {movie_id!r}") from None

    now = time.time() if now is None else now
    recent = conn.execute(
        "SELECT 1 FROM interactions WHERE user_id = ? AND movie_id = ? "
        "AND interaction_type = ? AND created_at > ? LIMIT 1",
        (user_id, movie_id, interaction_type, now - config.DUPLICATE_WINDOW_SECONDS),
    ).fetchone()
    if recent:
        return False

    with conn:
        conn.execute(
            "INSERT INTO interactions (user_id, movie_id, interaction_type, created_at) "
            "VALUES (?, ?, ?, ?)",
            (user_id, movie_id, interaction_type, now),
        )
    return True


def get_history(
    conn: sqlite3.Connection, user_id: str, limit: int = config.HISTORY_LIMIT
) -> list[Interaction]:
    """The user's newest interactions first, at most `limit` of them."""
    rows = conn.execute(
        "SELECT user_id, movie_id, interaction_type, created_at FROM interactions "
        "WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [Interaction(*row) for row in rows]


def get_recent_movies(
    conn: sqlite3.Connection,
    user_id: str,
    types: tuple[str, ...] = ("watch", "like", "favorite"),
    limit: int = 5,
) -> list[int]:
    """Movie ids the user most recently watched / liked / favourited."""
    placeholders = ", ".join("?" for _ in types)
    rows = conn.execute(
        f"SELECT movie_id, MAX(created_at) AS last FROM interactions "
        f"WHERE user_id = ? AND interaction_type IN ({placeholders}) "
        f"GROUP BY movie_id ORDER BY last DESC LIMIT ?",
        (user_id, *types, limit),
    ).fetchall()
    return [row[0] for row in rows]


def get_excluded_movie_ids(conn: sqlite3.Connection, user_id: str) -> set[int]:
    """Movies that must not be recommended again (watched, disliked, ...)."""
    placeholders = ", ".join("?" for _ in config.EXCLUDE_TYPES)
    rows = conn.execute(
        f"SELECT DISTINCT movie_id FROM interactions "
        f"WHERE user_id = ? AND interaction_type IN ({placeholders})",
        (user_id, *config.EXCLUDE_TYPES),
    ).fetchall()
    return {row[0] for row in rows}


def set_selected_genres(conn: sqlite3.Connection, user_id: str, genres: list[str]) -> None:
    """Replace the genres the user picked by hand (cold start)."""
    user_id = _clean_user_id(user_id)
    with conn:
        conn.execute("DELETE FROM user_genres WHERE user_id = ?", (user_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO user_genres (user_id, genre) VALUES (?, ?)",
            [(user_id, g) for g in genres],
        )


def get_selected_genres(conn: sqlite3.Connection, user_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT genre FROM user_genres WHERE user_id = ? ORDER BY genre", (user_id,)
    ).fetchall()
    return [row[0] for row in rows]
