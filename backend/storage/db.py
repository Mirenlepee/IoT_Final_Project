"""SQLite connection, migrations and backups of the game database (#24).

The database holds the game data only (players, spots, sessions, rounds); the
sensor time series live in InfluxDB (docs/architecture.md).
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

# Default location on the Pi (docs/architecture.md); override with GAME_DB_PATH.
DEFAULT_DB_PATH = "/var/lib/nature-guess/game.db"
MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def db_path_from_env() -> str:
    """Database path from the ``GAME_DB_PATH`` environment variable (see .env.example)."""
    return os.environ.get("GAME_DB_PATH", DEFAULT_DB_PATH)


def connect(path: str | os.PathLike | None = None) -> sqlite3.Connection:
    """Open the database with the settings every connection needs, and migrate it.

    ``":memory:"`` gives a fresh database, used by the tests.
    """
    path = str(path if path is not None else db_path_from_env())
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: the API uses the connection from worker threads.
    # That only turns off Python's check, it does not make sharing safe:
    # GameRepository runs one call at a time.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")    # off by default in SQLite
    conn.execute("PRAGMA busy_timeout = 5000")  # wait for a lock instead of failing at once
    if path != ":memory:":
        # WAL: readers (leaderboard) do not block the writer (a round being saved),
        # and online backups are safe while the API runs.
        conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    return conn


def migrations() -> list[tuple[int, Path]]:
    """Migration files ``NNNN_name.sql``, sorted by number."""
    found = []
    for file in MIGRATIONS_DIR.glob("*.sql"):
        number = int(file.name.split("_", 1)[0])
        found.append((number, file))
    return sorted(found)


def schema_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(conn: sqlite3.Connection) -> int:
    """Apply the migrations newer than the database's ``user_version``.

    Each migration runs in its own transaction together with the version bump,
    so a failed migration leaves the database at the previous version.
    Returns the final version.
    """
    current = schema_version(conn)
    for number, file in migrations():
        if number <= current:
            continue
        script = file.read_text(encoding="utf-8")
        # executescript() commits first, so wrap the script and the version in one transaction.
        try:
            conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
        except sqlite3.Error:
            if conn.in_transaction:
                conn.rollback()
            raise
        current = number
    return current


def backup(conn: sqlite3.Connection, destination: str | os.PathLike) -> Path:
    """Copy the live database to ``destination`` with SQLite's online backup API.

    Safe while the API is running (unlike copying the file, which can catch a
    half-written page). DEPENDENCY(#40): the daily cron job that calls this
    (``python -m storage.backup``) is added in the systemd/cron issue.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(destination) as target:
        conn.backup(target)
    target.close()
    return destination


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(moment: datetime) -> str:
    """UTC ISO 8601 with milliseconds and Z, e.g. 2026-11-17T09:15:00.000Z.

    The fixed format matters: timestamps are compared as text in SQL.
    """
    if moment.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"
