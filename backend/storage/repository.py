"""Data-access layer of the game: players, spots, sessions, rounds and leaderboards.

All SQL of the game lives here, so the API (#27) only calls these methods. The
rules (case-insensitive nicknames, finished sessions only, best session per
player, tie-breaks, abandoned sessions) come from docs/game-design.md (#4).
"""

from __future__ import annotations

import functools
import inspect
import json
import re
import secrets
import sqlite3
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from game import Difficulty, Question, RoundResult

from .db import schema_version, to_iso, utc_now

NICKNAME = re.compile(r"^[A-Za-z0-9_-]{3,16}$")
LOCAL_TZ = ZoneInfo("Europe/Madrid")  # "today" of the leaderboard is the local calendar day
ABANDON_AFTER = timedelta(minutes=15)


class NotFoundError(LookupError):
    """The requested player, spot or session does not exist."""


class InvalidStateError(RuntimeError):
    """The operation does not fit the session's state (e.g. a round in a finished session)."""


@dataclass(frozen=True)
class Player:
    id: int
    nickname: str
    created_at: str


@dataclass(frozen=True)
class Spot:
    id: str
    name: str
    lat: float
    lon: float
    osm_id: str | None = None


@dataclass(frozen=True)
class Session:
    id: int
    public_id: str | None
    player_id: int
    nickname: str
    spot_id: str
    difficulty: Difficulty
    question_order: tuple[Question, ...]
    status: str
    started_at: str
    finished_at: str | None
    total: int
    whisperer_count: int
    best_streak: int


@dataclass(frozen=True)
class PlayerStats:
    """Totals over the finished sessions of one player."""

    games_finished: int
    best_total: int
    best_streak: int
    whisperer_count: int


@dataclass(frozen=True)
class LeaderboardEntry:
    rank: int
    nickname: str
    total: int
    whisperer_count: int
    best_streak: int
    difficulty: str
    spot_id: str
    finished_at: str
    session_id: int


def day_bounds(day: date, tz: ZoneInfo = LOCAL_TZ) -> tuple[str, str]:
    """UTC [start, end) of a local calendar day, for the "today" leaderboards."""
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return to_iso(start), to_iso(end)


def validate_nickname(nickname: str) -> str:
    """3–16 letters, digits, ``_`` or ``-``. Raises ``ValueError`` otherwise."""
    if not isinstance(nickname, str) or not NICKNAME.match(nickname):
        raise ValueError("the nickname must have 3-16 letters, digits, '_' or '-'")
    return nickname


def _one_thread_at_a_time(cls):
    """Run every public method of ``cls`` holding ``self.lock``.

    Applied to the whole class so that a new method cannot forget the lock.
    """

    def locked(method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            with self.lock:
                return method(self, *args, **kwargs)

        return wrapper

    for name, member in list(vars(cls).items()):
        if inspect.isfunction(member) and not name.startswith("_"):
            setattr(cls, name, locked(member))
    return cls


@_one_thread_at_a_time
class GameRepository:
    """Repository over one SQLite connection (see ``storage.db.connect``).

    It is safe to share between threads: the API calls it from FastAPI's thread
    pool, and one connection used by two threads at once mixes up their rows and
    transactions. Each method therefore runs alone. A sequence of calls is not
    atomic: the guess endpoint locks its session for that.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.lock = threading.RLock()  # reentrant: methods call each other

    def ping(self) -> int:
        """A cheap query for ``/health``: the schema version, if the database answers."""
        self.conn.execute("SELECT 1").fetchone()
        return schema_version(self.conn)

    # --- Players -------------------------------------------------------------

    def get_or_create_player(self, nickname: str, now: datetime | None = None) -> Player:
        """The player with this nickname (any case), created on first use."""
        validate_nickname(nickname)
        with self.conn:
            self.conn.execute(
                "INSERT INTO players (nickname, created_at) VALUES (?, ?) "
                "ON CONFLICT (nickname) DO NOTHING",
                (nickname, to_iso(now or utc_now())),
            )
        return self.get_player(nickname)

    def get_player(self, nickname: str) -> Player:
        row = self.conn.execute(
            "SELECT id, nickname, created_at FROM players WHERE nickname = ?", (nickname,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"player {nickname!r}")
        return Player(**dict(row))

    def delete_player(self, nickname: str) -> None:
        """Remove a player and all their sessions (the keeper's tool for offensive nicknames)."""
        with self.conn:
            deleted = self.conn.execute("DELETE FROM players WHERE nickname = ?", (nickname,)).rowcount
        if not deleted:
            raise NotFoundError(f"player {nickname!r}")

    # --- Spots -----------------------------------------------------------------

    def upsert_spot(self, spot: Spot, now: datetime | None = None) -> None:
        """Add a spot, or update its name and position if the id exists."""
        with self.conn:
            self.conn.execute(
                "INSERT INTO spots (id, name, lat, lon, osm_id, created_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET name = excluded.name, lat = excluded.lat, "
                "lon = excluded.lon, osm_id = excluded.osm_id",
                (spot.id, spot.name, spot.lat, spot.lon, spot.osm_id, to_iso(now or utc_now())),
            )

    def get_spot(self, spot_id: str) -> Spot:
        row = self.conn.execute(
            "SELECT id, name, lat, lon, osm_id FROM spots WHERE id = ?", (spot_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"spot {spot_id!r}")
        return Spot(**dict(row))

    def list_spots(self) -> list[Spot]:
        rows = self.conn.execute("SELECT id, name, lat, lon, osm_id FROM spots ORDER BY name")
        return [Spot(**dict(row)) for row in rows]

    # --- Sessions and rounds -------------------------------------------------------

    def create_session(
        self,
        player_id: int,
        spot_id: str,
        difficulty: Difficulty,
        question_order: Iterable[Question],
        now: datetime | None = None,
    ) -> int:
        """Start a session; ``question_order`` is the one drawn by ``game.GameSession``.

        The session also gets a random ``public_id`` (8 hex characters), the
        only id the API shows (migration 0002).
        """
        order = json.dumps([Question(q).value for q in question_order])
        for _ in range(5):  # a collision of 32 random bits is very unlikely; retry anyway
            try:
                with self.conn:
                    cursor = self.conn.execute(
                        "INSERT INTO sessions (player_id, spot_id, difficulty, question_order, started_at, "
                        "public_id) VALUES (?, ?, ?, ?, ?, ?)",
                        (player_id, spot_id, Difficulty(difficulty).value, order,
                         to_iso(now or utc_now()), secrets.token_hex(4)),
                    )
                return cursor.lastrowid
            except sqlite3.IntegrityError as error:
                if "public_id" in str(error):
                    continue
                raise NotFoundError(str(error)) from error  # unknown player or spot
        raise RuntimeError("could not generate a unique session id")

    def get_session_by_public_id(self, public_id: str) -> Session:
        """The session with this public id (the id of the API)."""
        row = self.conn.execute(
            "SELECT s.*, p.nickname FROM sessions s JOIN players p ON p.id = s.player_id "
            "WHERE s.public_id = ?",
            (public_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"session {public_id}")
        return self._session(row)

    def get_session(self, session_id: int) -> Session:
        row = self.conn.execute(
            "SELECT s.*, p.nickname FROM sessions s JOIN players p ON p.id = s.player_id WHERE s.id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"session {session_id}")
        return self._session(row)

    def record_round(self, session_id: int, result: RoundResult, now: datetime | None = None) -> int:
        """Store the result of ``GameSession.play()``. Returns the round number (1-based)."""
        session = self.get_session(session_id)
        if session.status != "active":
            raise InvalidStateError(f"session {session_id} is {session.status}")
        number = self.conn.execute(
            "SELECT COUNT(*) FROM rounds WHERE session_id = ?", (session_id,)
        ).fetchone()[0] + 1
        if number > len(session.question_order):
            raise InvalidStateError(f"session {session_id} has no round {number}")
        with self.conn:
            self.conn.execute(
                "INSERT INTO rounds (session_id, round_number, question, guess, actual, void, base_score, "
                "hit, whisperer, streak, multiplier, bonus, points, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id, number, result.question.value, result.guess, result.actual,
                    int(result.void), result.base_score, int(result.hit), int(result.whisperer),
                    result.streak, result.multiplier, result.bonus, result.points,
                    to_iso(now or utc_now()),
                ),
            )
        return number

    def rounds(self, session_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM rounds WHERE session_id = ? ORDER BY round_number", (session_id,)
        ).fetchall()

    def rounds_for_analytics(self, spot_id: str, start: str, stop: str) -> list[dict]:
        """Finished-session rounds for a spot in the half-open UTC interval ``[start, stop)``."""
        rows = self.conn.execute(
            """
            SELECT r.question, r.guess, r.actual, r.void, s.difficulty
            FROM rounds r JOIN sessions s ON s.id = r.session_id
            WHERE s.spot_id = ? AND s.status = 'finished'
              AND r.created_at >= ? AND r.created_at < ?
              AND r.void = 0
            ORDER BY r.created_at, r.session_id, r.round_number
            """,
            (spot_id, start, stop),
        )
        return [dict(row) for row in rows]

    def finish_session(self, session_id: int, now: datetime | None = None) -> Session:
        """Close the session and store its summary, computed from its rounds."""
        session = self.get_session(session_id)
        if session.status != "active":
            raise InvalidStateError(f"session {session_id} is {session.status}")
        with self.conn:
            self.conn.execute(
                """
                UPDATE sessions SET
                    status = 'finished',
                    finished_at = ?,
                    total = (SELECT COALESCE(SUM(points), 0) FROM rounds WHERE session_id = sessions.id),
                    whisperer_count = (SELECT COALESCE(SUM(whisperer), 0) FROM rounds WHERE session_id = sessions.id),
                    best_streak = (SELECT COALESCE(MAX(streak), 0) FROM rounds WHERE session_id = sessions.id)
                WHERE id = ?
                """,
                (to_iso(now or utc_now()), session_id),
            )
        return self.get_session(session_id)

    def abandon_stale_sessions(self, now: datetime | None = None, after: timedelta = ABANDON_AFTER) -> int:
        """Mark as abandoned the active sessions started more than ``after`` ago.

        They stay in the player's history but never reach the leaderboard.
        Returns how many were abandoned.
        """
        limit = to_iso((now or utc_now()) - after)
        with self.conn:
            return self.conn.execute(
                "UPDATE sessions SET status = 'abandoned' WHERE status = 'active' AND started_at < ?",
                (limit,),
            ).rowcount

    def player_history(self, nickname: str, limit: int = 20) -> list[Session]:
        """The player's sessions, newest first (any status)."""
        rows = self.conn.execute(
            "SELECT s.*, p.nickname FROM sessions s JOIN players p ON p.id = s.player_id "
            "WHERE p.nickname = ? ORDER BY s.started_at DESC, s.id DESC LIMIT ?",
            (nickname, limit),
        ).fetchall()
        return [self._session(row) for row in rows]

    def player_stats(self, nickname: str) -> PlayerStats:
        """Totals over all the finished sessions, not only the ones ``player_history``
        returns. All zeros for a nickname that never finished a game."""
        row = self.conn.execute(
            "SELECT COUNT(*) AS games_finished, COALESCE(MAX(s.total), 0) AS best_total, "
            "COALESCE(MAX(s.best_streak), 0) AS best_streak, "
            "COALESCE(SUM(s.whisperer_count), 0) AS whisperer_count "
            "FROM sessions s JOIN players p ON p.id = s.player_id "
            "WHERE p.nickname = ? AND s.status = 'finished'",
            (nickname,),
        ).fetchone()
        return PlayerStats(**dict(row))

    # --- Leaderboard -------------------------------------------------------------------

    _RANKING_SQL = """
        WITH best AS (
            -- Best finished session of each player in the view.
            SELECT s.*, p.nickname,
                   ROW_NUMBER() OVER (
                       PARTITION BY s.player_id
                       ORDER BY s.total DESC, s.whisperer_count DESC, s.finished_at ASC, s.id ASC
                   ) AS player_rank
            FROM sessions s JOIN players p ON p.id = s.player_id
            WHERE s.status = 'finished'
              AND (:spot_id IS NULL OR s.spot_id = :spot_id)
              AND (:since IS NULL OR s.finished_at >= :since)
              AND (:until IS NULL OR s.finished_at < :until)
        )
        SELECT ROW_NUMBER() OVER (
                   ORDER BY total DESC, whisperer_count DESC, finished_at ASC, id ASC
               ) AS rank,
               nickname, total, whisperer_count, best_streak, difficulty, spot_id, finished_at,
               id AS session_id
        FROM best
        WHERE player_rank = 1
        ORDER BY rank
    """

    def leaderboard(
        self,
        spot_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 10,
    ) -> list[LeaderboardEntry]:
        """Top players of a view: all spots or one (``spot_id``), all-time or a
        period (``since``/``until``, UTC ISO, e.g. from ``day_bounds``)."""
        rows = self.conn.execute(
            f"SELECT * FROM ({self._RANKING_SQL}) LIMIT :limit",
            {"spot_id": spot_id, "since": since, "until": until, "limit": limit},
        )
        return [LeaderboardEntry(**dict(row)) for row in rows]

    def leaderboard_position(
        self,
        nickname: str,
        spot_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> LeaderboardEntry | None:
        """The player's entry in a view (to show it below the top 10), or None."""
        row = self.conn.execute(
            f"SELECT * FROM ({self._RANKING_SQL}) WHERE nickname = :nickname COLLATE NOCASE",
            {"spot_id": spot_id, "since": since, "until": until, "nickname": nickname},
        ).fetchone()
        return LeaderboardEntry(**dict(row)) if row else None

    # --- Helpers -------------------------------------------------------------------------

    @staticmethod
    def _session(row: sqlite3.Row) -> Session:
        return Session(
            id=row["id"],
            public_id=row["public_id"],
            player_id=row["player_id"],
            nickname=row["nickname"],
            spot_id=row["spot_id"],
            difficulty=Difficulty(row["difficulty"]),
            question_order=tuple(Question(q) for q in json.loads(row["question_order"])),
            status=row["status"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            total=row["total"],
            whisperer_count=row["whisperer_count"],
            best_streak=row["best_streak"],
        )
