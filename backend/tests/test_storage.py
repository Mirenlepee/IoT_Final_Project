"""Tests of the game database (#24), against in-memory SQLite."""

import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from game import Difficulty, GameSession, Question
from storage import (
    GameRepository,
    InvalidStateError,
    NotFoundError,
    Spot,
    connect,
    day_bounds,
    migrate,
    schema_version,
    to_iso,
)
from storage.backup import backup_and_rotate
from storage.init_db import DEFAULT_SEED, load_spots

T0 = datetime(2026, 11, 17, 9, 0, tzinfo=timezone.utc)
TEMP, HUM, LIGHT, DIST = Question.TEMPERATURE, Question.HUMIDITY, Question.LIGHT, Question.DISTANCE_OBJECT
NORMAL_ORDER = [TEMP, HUM, LIGHT, DIST]


@pytest.fixture
def conn():
    connection = connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def repo(conn):
    repository = GameRepository(conn)
    repository.upsert_spot(Spot("dona-casilda", "Parque de Doña Casilda", 43.2658, -2.9416), now=T0)
    repository.upsert_spot(Spot("europa", "Parque Europa", 43.2538, -2.9048), now=T0)
    return repository


def play_session(repo, nickname, guesses_and_actuals, spot="dona-casilda", order=NORMAL_ORDER,
                 difficulty=Difficulty.NORMAL, start=T0, finish=True):
    """Play a whole session with the real game logic (#23) and store it."""
    player = repo.get_or_create_player(nickname, now=start)
    game = GameSession(difficulty, order=order)
    session_id = repo.create_session(player.id, spot, difficulty, game.questions, now=start)
    for i, (guess, actual) in enumerate(guesses_and_actuals):
        repo.record_round(session_id, game.play(guess, actual), now=start + timedelta(seconds=30 * (i + 1)))
    if finish:
        repo.finish_session(session_id, now=start + timedelta(minutes=3))
    return session_id


PERFECT = [(18.0, 18.0), (65, 65), (1000, 1000), (120, 120)]                 # 520
DOC_EXAMPLE = [(19.0, 18.0), (64, 65), (1100, 1000), (150, 120)]             # 240 (docs/game-design.md)
WEAK = [(25.0, 18.0), (90, 65), (5000, 1000), (300, 120)]                    # 0


# --- Schema and migrations ------------------------------------------------------------------


def test_new_database_is_at_the_latest_version(conn):
    assert schema_version(conn) == 2
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"players", "spots", "sessions", "rounds"} <= tables


def test_migrate_twice_does_nothing(conn):
    assert migrate(conn) == 2
    assert schema_version(conn) == 2


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO sessions (player_id, spot_id, difficulty, question_order, started_at) "
            "VALUES (999, 'nowhere', 'normal', '[]', 'x')"
        )


def test_file_database_uses_wal_and_creates_its_folder(tmp_path):
    path = tmp_path / "data" / "game.db"
    connection = connect(path)
    assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    connection.close()
    assert path.exists()


def test_db_path_comes_from_the_environment(monkeypatch, tmp_path):
    from storage import db_path_from_env

    monkeypatch.setenv("GAME_DB_PATH", str(tmp_path / "x.db"))
    assert db_path_from_env() == str(tmp_path / "x.db")
    monkeypatch.delenv("GAME_DB_PATH")
    assert db_path_from_env() == "/var/lib/nature-guess/game.db"


# --- Players -------------------------------------------------------------------------------------


def test_nicknames_are_case_insensitive(repo):
    first = repo.get_or_create_player("Ane")
    again = repo.get_or_create_player("ANE")
    assert again.id == first.id
    assert again.nickname == "Ane"  # keeps the original spelling


@pytest.mark.parametrize("nickname", ["ab", "a" * 17, "with space", "ñandú", "", "x;DROP"])
def test_invalid_nicknames_are_rejected(repo, nickname):
    with pytest.raises(ValueError):
        repo.get_or_create_player(nickname)


def test_deleting_a_player_removes_their_sessions_and_rounds(repo, conn):
    play_session(repo, "rude-name", PERFECT)
    repo.delete_player("RUDE-NAME")
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM rounds").fetchone()[0] == 0
    with pytest.raises(NotFoundError):
        repo.delete_player("rude-name")


# --- Spots ----------------------------------------------------------------------------------------------


def test_upsert_spot_updates_in_place(repo):
    repo.upsert_spot(Spot("europa", "Parque Europa (Txurdinaga)", 43.25, -2.90, "way/39021466"))
    spot = repo.get_spot("europa")
    assert spot.name == "Parque Europa (Txurdinaga)"
    assert spot.osm_id == "way/39021466"
    assert len(repo.list_spots()) == 2


@pytest.mark.parametrize(
    "spot",
    [Spot("Bad Id", "x", 43, -2), Spot("ok-id", "x", 91, -2), Spot("ok-id", "x", 43, 181)],
)
def test_invalid_spots_are_rejected(repo, spot):
    with pytest.raises(sqlite3.IntegrityError):
        repo.upsert_spot(spot)


def test_seed_spots_load(repo):
    for spot in load_spots(DEFAULT_SEED):
        repo.upsert_spot(spot)
    assert "dona-casilda" in [s.id for s in repo.list_spots()]


def test_unknown_spot_or_player_cannot_start_a_session(repo):
    player = repo.get_or_create_player("ane")
    with pytest.raises(NotFoundError):
        repo.create_session(player.id, "nowhere", Difficulty.NORMAL, NORMAL_ORDER)
    with pytest.raises(NotFoundError):
        repo.create_session(999, "europa", Difficulty.NORMAL, NORMAL_ORDER)


# --- Sessions and rounds ---------------------------------------------------------------------------------


def test_doc_example_session_is_stored_with_its_summary(repo):
    session_id = play_session(repo, "ane", DOC_EXAMPLE)
    session = repo.get_session(session_id)
    assert session.status == "finished"
    assert (session.total, session.whisperer_count, session.best_streak) == (240, 1, 3)
    assert session.question_order == tuple(NORMAL_ORDER)
    rounds = repo.rounds(session_id)
    assert [r["points"] for r in rounds] == [50, 110, 80, 0]
    assert [r["question"] for r in rounds] == ["temperature", "humidity", "light", "distance_object"]


def test_analytics_rounds_are_limited_to_finished_spot_sessions_and_utc_day(repo):
    play_session(repo, "same-spot", PERFECT)
    play_session(repo, "other-spot", PERFECT, spot="europa")
    play_session(repo, "next-day", PERFECT, start=T0 + timedelta(days=1))
    player = repo.get_or_create_player("active")
    game = GameSession(Difficulty.NORMAL, order=NORMAL_ORDER)
    active_session = repo.create_session(
        player.id, "dona-casilda", Difficulty.NORMAL, NORMAL_ORDER, now=T0
    )
    repo.record_round(active_session, game.play(18, 18), now=T0 + timedelta(seconds=1))
    void_player = repo.get_or_create_player("void-round")
    void_game = GameSession(Difficulty.NORMAL, order=NORMAL_ORDER)
    void_session = repo.create_session(
        void_player.id, "dona-casilda", Difficulty.NORMAL, NORMAL_ORDER, now=T0
    )
    repo.record_round(void_session, void_game.play(18, None), now=T0 + timedelta(seconds=2))
    repo.finish_session(void_session, now=T0 + timedelta(minutes=3))

    rows = repo.rounds_for_analytics(
        "dona-casilda",
        to_iso(T0),
        to_iso(T0 + timedelta(days=1)),
    )

    assert len(rows) == 4
    assert {row["question"] for row in rows} == {
        "temperature", "humidity", "light", "distance_object"
    }


def test_void_round_is_stored_with_null_actual(repo):
    player = repo.get_or_create_player("ane")
    game = GameSession(Difficulty.NORMAL, order=NORMAL_ORDER)
    session_id = repo.create_session(player.id, "europa", Difficulty.NORMAL, game.questions)
    repo.record_round(session_id, game.play(18.0, None))
    row = repo.rounds(session_id)[0]
    assert row["void"] == 1 and row["actual"] is None and row["points"] == 0


def test_no_rounds_after_the_session_is_finished(repo):
    player = repo.get_or_create_player("ane")
    game = GameSession(Difficulty.NORMAL, order=NORMAL_ORDER)
    session_id = repo.create_session(player.id, "europa", Difficulty.NORMAL, game.questions)
    result = game.play(18.0, 18.0)
    repo.finish_session(session_id)
    with pytest.raises(InvalidStateError):
        repo.record_round(session_id, result)
    with pytest.raises(InvalidStateError):
        repo.finish_session(session_id)


def test_no_more_rounds_than_questions(repo):
    session_id = play_session(repo, "ane", PERFECT, finish=False)
    extra = GameSession(Difficulty.NORMAL, order=NORMAL_ORDER).play(18.0, 18.0)
    with pytest.raises(InvalidStateError):
        repo.record_round(session_id, extra)


def test_stale_active_sessions_are_abandoned(repo):
    old = play_session(repo, "ane", PERFECT[:2], finish=False, start=T0)
    recent = play_session(repo, "bea", PERFECT[:2], finish=False, start=T0 + timedelta(minutes=10))
    assert repo.abandon_stale_sessions(now=T0 + timedelta(minutes=16)) == 1
    assert repo.get_session(old).status == "abandoned"
    assert repo.get_session(recent).status == "active"


def test_player_history_newest_first_with_any_status(repo):
    first = play_session(repo, "ane", WEAK, start=T0)
    second = play_session(repo, "ane", PERFECT[:1], start=T0 + timedelta(hours=1), finish=False)
    history = repo.player_history("ANE")
    assert [s.id for s in history] == [second, first]
    assert [s.status for s in history] == ["active", "finished"]


# --- Leaderboard ----------------------------------------------------------------------------------------------


def test_leaderboard_best_session_per_player_and_order(repo):
    play_session(repo, "ane", DOC_EXAMPLE)                              # 240
    play_session(repo, "ane", PERFECT, start=T0 + timedelta(hours=1))   # 520: Ane's best
    play_session(repo, "bea", DOC_EXAMPLE)                              # 240
    play_session(repo, "carlos", WEAK)                                  # 0
    board = repo.leaderboard()
    assert [(e.rank, e.nickname, e.total) for e in board] == [(1, "ane", 520), (2, "bea", 240), (3, "carlos", 0)]


def test_equal_totals_break_by_earlier_finish(repo):
    play_session(repo, "late", DOC_EXAMPLE, start=T0 + timedelta(hours=2))   # 240, 1 whisperer
    play_session(repo, "early", DOC_EXAMPLE, start=T0)                       # 240, 1 whisperer, earlier
    assert [e.nickname for e in repo.leaderboard()] == ["early", "late"]


def test_equal_totals_break_by_whisperers_first(repo, conn):
    early = play_session(repo, "early", DOC_EXAMPLE, start=T0)
    late = play_session(repo, "late", DOC_EXAMPLE, start=T0 + timedelta(hours=2))
    # Same total, but the later session has more Nature Whisperer rounds: it ranks first.
    conn.execute("UPDATE sessions SET whisperer_count = 0 WHERE id = ?", (early,))
    conn.execute("UPDATE sessions SET whisperer_count = 2 WHERE id = ?", (late,))
    assert [e.nickname for e in repo.leaderboard()] == ["late", "early"]


def test_unfinished_and_abandoned_sessions_are_not_ranked(repo):
    play_session(repo, "ane", PERFECT, finish=False)
    play_session(repo, "bea", PERFECT, finish=False)
    repo.abandon_stale_sessions(now=T0 + timedelta(hours=1))
    assert repo.leaderboard() == []


def test_leaderboard_per_spot(repo):
    play_session(repo, "ane", PERFECT, spot="europa")
    play_session(repo, "bea", DOC_EXAMPLE, spot="dona-casilda")
    assert [e.nickname for e in repo.leaderboard(spot_id="dona-casilda")] == ["bea"]
    assert [e.nickname for e in repo.leaderboard()] == ["ane", "bea"]


def test_leaderboard_today_uses_the_local_day(repo):
    # 23:30 in Madrid on 16 Nov is 22:30 UTC: it belongs to the 16th, not the 17th.
    play_session(repo, "night-owl", PERFECT, start=datetime(2026, 11, 16, 22, 27, tzinfo=timezone.utc))
    play_session(repo, "morning", DOC_EXAMPLE, start=T0)
    since, until = day_bounds(date(2026, 11, 17))
    assert (since, until) == ("2026-11-16T23:00:00.000Z", "2026-11-17T23:00:00.000Z")
    assert [e.nickname for e in repo.leaderboard(since=since, until=until)] == ["morning"]


def test_leaderboard_limit_and_own_position(repo):
    for i in range(12):
        play_session(repo, f"player-{i:02d}", DOC_EXAMPLE, start=T0 + timedelta(minutes=i))
    play_session(repo, "last", WEAK)
    board = repo.leaderboard(limit=10)
    assert len(board) == 10
    position = repo.leaderboard_position("LAST")
    assert position.rank == 13 and position.total == 0
    assert repo.leaderboard_position("nobody") is None


# --- Timestamps and backups ---------------------------------------------------------------------------------


def test_timestamps_are_utc_iso_with_milliseconds():
    madrid = timezone(timedelta(hours=1))
    assert to_iso(datetime(2026, 11, 17, 10, 15, 0, 123456, tzinfo=madrid)) == "2026-11-17T09:15:00.123Z"
    with pytest.raises(ValueError):
        to_iso(datetime(2026, 11, 17, 10, 15))  # naive


def test_backup_copies_the_data_and_rotates(tmp_path):
    db = tmp_path / "game.db"
    repo = GameRepository(connect(db))
    repo.upsert_spot(Spot("europa", "Parque Europa", 43.25, -2.90))
    play_session(repo, "ane", PERFECT, spot="europa")
    repo.conn.close()

    dest = tmp_path / "backups"
    dest.mkdir()
    for old in ["game-20260101-030000.db", "game-20260102-030000.db", "game-20260103-030000.db"]:
        (dest / old).write_bytes(b"")
    target, removed = backup_and_rotate(str(db), dest, keep=2)

    assert [p.name for p in removed] == ["game-20260101-030000.db", "game-20260102-030000.db"]
    assert sorted(p.name for p in dest.iterdir()) == ["game-20260103-030000.db", target.name]
    copy = GameRepository(connect(target))
    assert [e.total for e in copy.leaderboard()] == [520]
    copy.conn.close()


def test_sessions_get_a_random_public_id(repo):
    first = repo.get_session(play_session(repo, "ane", PERFECT))
    second = repo.get_session(play_session(repo, "bea", PERFECT))
    assert len(first.public_id) == 8 and first.public_id != second.public_id
    assert repo.get_session_by_public_id(first.public_id).id == first.id
    with pytest.raises(NotFoundError):
        repo.get_session_by_public_id("deadbeef")
