"""Game endpoints (#27), exactly as docs/api-contract.md defines them.

    POST /api/sessions                 {"nickname", "difficulty"}   -> Session (first question)
    GET  /api/sessions/{id}                                         -> Session (resume after a reload)
    POST /api/sessions/{id}/guesses    {"question", "value"}        -> {result, session}
    GET  /api/leaderboard?scope=&period=&nickname=
    GET  /api/players/{nickname}/history                            (#33)

**The real value is never in a response before the guess**: a Session only
holds the question (id, quantity, unit, range); the value is measured when the
guess arrives (``app/measure.py``) and only the guess response contains it.

The game state is rebuilt on every request by replaying the stored rounds
through ``game.GameSession`` (the contract's "restore"), so the API keeps no
game state in memory. Wording and hints of the questions belong to the UI.

Guesses of the same session are handled one after the other (``_session_turn``),
so a guess sent twice is scored once and the second request gets
``question_mismatch``. This holds for one API process, which is how it runs.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.errors import ApiError
from app.readings_store import UNITS
from game import DEFAULT_CONFIG, Difficulty, GameSession, InvalidGuessError, Question, RoundResult, validate_guess
from storage import GameRepository, LeaderboardEntry, NotFoundError, Session, day_bounds, to_iso
from storage.repository import ABANDON_AFTER, LOCAL_TZ

router = APIRouter(tags=["game"])

NICKNAME_PATTERN = r"^[A-Za-z0-9_-]{3,16}$"
SessionId = Annotated[str, Path(description="Id of the session, as returned by `POST /api/sessions`")]
HISTORY_LIMIT = 20  # sessions listed in a player's history; the totals count them all


# --- Models (shapes of docs/api-contract.md) ------------------------------------------------------


class QuestionOut(BaseModel):
    id: str
    quantity: str
    unit: str
    min: float
    max: float
    step: float


class SpotOut(BaseModel):
    id: str
    name: str


class RoundResultOut(BaseModel):
    question: str
    guess: float
    actual: float | None = Field(description="null when the station could not measure: the round is void")
    unit: str
    void: bool
    base_score: int
    hit: bool
    whisperer: bool
    streak: int
    multiplier: float
    bonus: int
    points: int


class Summary(BaseModel):
    total: int
    whisperer_count: int
    best_streak: int
    rounds: list[RoundResultOut]


class SessionOut(BaseModel):
    """The state of a session. Never contains the real value of `question`."""

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id": "5f0c1e0a", "nickname": "Ane", "difficulty": "normal",
        "spot": {"id": "dona-casilda", "name": "Parque de Doña Casilda"},
        "status": "in_progress", "hints": False,
        "started_at": "2026-12-01T10:02:11.000Z", "expires_at": "2026-12-01T10:17:11.000Z",
        "round": 1, "rounds_total": 4, "total": 0, "streak": 0,
        "question": {"id": "temperature", "quantity": "temperature", "unit": "°C",
                     "min": -20, "max": 50, "step": 0.5},
        "summary": None,
    }]})
    id: str
    nickname: str
    difficulty: str
    spot: SpotOut
    status: Literal["in_progress", "finished"]
    hints: bool
    started_at: str
    expires_at: str
    round: int
    rounds_total: int
    total: int
    streak: int
    question: QuestionOut | None
    summary: Summary | None


class SessionIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"nickname": "Ane", "difficulty": "normal"}]})
    nickname: str = Field(pattern=NICKNAME_PATTERN, description="3-16 letters, digits, _ or -. No personal data")
    difficulty: Literal["easy", "normal", "hard"]


class GuessIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"question": "humidity", "value": 64}]})
    question: str = Field(description="The current question; a stale one gets 409 question_mismatch")
    # strict: a number, not a string such as "18.5".
    value: float = Field(strict=True)


class GuessOut(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "result": {"question": "humidity", "guess": 64, "actual": 65, "unit": "% RH", "void": False,
                   "base_score": 90, "hit": True, "whisperer": True, "streak": 2, "multiplier": 1.0,
                   "bonus": 20, "points": 110},
        "session": {
            "id": "5f0c1e0a", "nickname": "Ane", "difficulty": "normal",
            "spot": {"id": "dona-casilda", "name": "Parque de Doña Casilda"},
            "status": "in_progress", "hints": False,
            "started_at": "2026-12-01T10:02:11.000Z", "expires_at": "2026-12-01T10:17:11.000Z",
            "round": 3, "rounds_total": 4, "total": 160, "streak": 2,
            "question": {"id": "light", "quantity": "light", "unit": "lux", "min": 0, "max": 100000, "step": 1},
            "summary": None,
        },
    }]})
    result: RoundResultOut
    session: SessionOut


class LeaderboardRow(BaseModel):
    position: int
    nickname: str
    total: int
    whisperer_count: int
    best_streak: int
    difficulty: str
    finished_at: str


class Leaderboard(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "scope": "all", "period": "all_time", "spot": None,
        "entries": [{"position": 1, "nickname": "Ane", "total": 510, "whisperer_count": 2,
                     "best_streak": 5, "difficulty": "hard", "finished_at": "2026-12-01T10:09:40.000Z"}],
        "me": None,
    }]})
    scope: Literal["all", "spot"]
    period: Literal["all_time", "today"]
    spot: SpotOut | None
    entries: list[LeaderboardRow]
    me: LeaderboardRow | None


class HistorySession(BaseModel):
    """One session of a player's history. **No session id on purpose**: with the
    id of a game in progress anybody could answer its questions."""

    status: Literal["finished", "in_progress", "abandoned"]
    difficulty: str
    spot: SpotOut
    started_at: str
    finished_at: str | None
    total: int | None = Field(description="null unless the session is finished, like the two below")
    whisperer_count: int | None
    best_streak: int | None


class PlayerHistory(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "nickname": "Ane", "games_finished": 1, "best_total": 510, "best_streak": 5, "whisperer_count": 2,
        "sessions": [{
            "status": "finished", "difficulty": "hard",
            "spot": {"id": "dona-casilda", "name": "Parque de Doña Casilda"},
            "started_at": "2026-12-01T10:02:11.000Z", "finished_at": "2026-12-01T10:09:40.000Z",
            "total": 510, "whisperer_count": 2, "best_streak": 5,
        }],
    }]})
    nickname: str
    games_finished: int
    best_total: int
    best_streak: int
    whisperer_count: int
    sessions: list[HistorySession]


# --- Helpers -----------------------------------------------------------------------------------------

# Session id -> [its lock, number of requests using it]. Entries are removed
# when nobody uses them, so the table does not grow with the games played.
_turns: dict[str, list] = {}
_turns_guard = threading.Lock()


@contextmanager
def _session_turn(session_id: str) -> Iterator[None]:
    """Wait until no other request is changing this session. Other sessions go on."""
    with _turns_guard:
        entry = _turns.setdefault(session_id, [threading.Lock(), 0])
        entry[1] += 1
    try:
        with entry[0]:
            yield
    finally:
        with _turns_guard:
            entry[1] -= 1
            if not entry[1]:
                del _turns[session_id]


def _repo(request: Request) -> GameRepository:
    return request.app.state.repo


def _now(request: Request) -> datetime:
    return getattr(request.app.state, "clock", lambda: datetime.now(timezone.utc))()


def _question(question: Question) -> QuestionOut:
    allowed = DEFAULT_CONFIG.input_ranges[question.quantity]
    quantity = question.quantity.value
    return QuestionOut(id=question.value, quantity=quantity, unit=UNITS[quantity],
                       min=allowed.minimum, max=allowed.maximum, step=allowed.step)


def _result(result: RoundResult) -> RoundResultOut:
    return RoundResultOut(
        question=result.question.value, guess=result.guess, actual=result.actual,
        unit=UNITS[result.question.quantity.value], void=result.void, base_score=result.base_score,
        hit=result.hit, whisperer=result.whisperer, streak=result.streak,
        multiplier=result.multiplier, bonus=result.bonus, points=result.points,
    )


def _restore(repo: GameRepository, session: Session) -> GameSession:
    """Rebuild the game state by replaying the stored rounds (deterministic)."""
    game = GameSession(session.difficulty, order=list(session.question_order))
    for row in repo.rounds(session.id):
        game.play(row["guess"], row["actual"])
    return game


def _view(repo: GameRepository, session: Session, game: GameSession) -> SessionOut:
    spot = repo.get_spot(session.spot_id)
    started = datetime.fromisoformat(session.started_at.replace("Z", "+00:00"))
    finished = game.finished
    return SessionOut(
        id=session.public_id, nickname=session.nickname, difficulty=session.difficulty.value,
        spot=SpotOut(id=spot.id, name=spot.name),
        status="finished" if finished else "in_progress", hints=game.hints,
        started_at=session.started_at, expires_at=to_iso(started + ABANDON_AFTER),
        round=len(game.questions) if finished else len(game.rounds) + 1,
        rounds_total=len(game.questions), total=game.total, streak=game.streak,
        question=None if finished else _question(game.current_question),
        summary=Summary(total=game.total, whisperer_count=game.whisperer_count,
                        best_streak=game.best_streak, rounds=[_result(r) for r in game.rounds])
        if finished else None,
    )


def _load(request: Request, session_id: str) -> Session:
    """The session, or 404 session_not_found / 410 session_expired (contract)."""
    repo = _repo(request)
    repo.abandon_stale_sessions(now=_now(request))
    try:
        session = repo.get_session_by_public_id(session_id)
    except NotFoundError:
        raise ApiError(404, "session_not_found", f"unknown session {session_id}") from None
    if session.status == "abandoned":
        raise ApiError(410, "session_expired", f"session {session_id} passed its 15 minutes")
    return session


def _feedback(result: RoundResult) -> str:
    if result.void:
        return "void"
    if result.whisperer:
        return "whisperer"
    return "hit" if result.hit else "miss"


def _row(entry: LeaderboardEntry) -> LeaderboardRow:
    return LeaderboardRow(position=entry.rank, nickname=entry.nickname, total=entry.total,
                          whisperer_count=entry.whisperer_count, best_streak=entry.best_streak,
                          difficulty=entry.difficulty, finished_at=entry.finished_at)


def _history_session(session: Session, spot: SpotOut) -> HistorySession:
    finished = session.status == "finished"
    return HistorySession(
        status="in_progress" if session.status == "active" else session.status,
        difficulty=session.difficulty.value, spot=spot,
        started_at=session.started_at, finished_at=session.finished_at,
        total=session.total if finished else None,
        whisperer_count=session.whisperer_count if finished else None,
        best_streak=session.best_streak if finished else None,
    )


# --- Endpoints ---------------------------------------------------------------------------------------------


@router.post("/sessions", response_model=SessionOut, status_code=201, summary="Start a session")
def start_session(body: SessionIn, request: Request) -> SessionOut:
    """Creates the player if the nickname is new (case-insensitive, the first
    spelling is kept), picks the station's current spot, draws the question
    order and returns the Session with the first question."""
    repo = _repo(request)
    spot_id = request.app.state.settings.spot_id
    repo.get_spot(spot_id)  # a missing spot is a deployment error (run storage.init_db)
    player = repo.get_or_create_player(body.nickname, now=_now(request))
    # app.state.rng lets tests fix the question order; normally it is random.
    game = GameSession(Difficulty(body.difficulty), rng=getattr(request.app.state, "rng", None))
    row_id = repo.create_session(player.id, spot_id, game.difficulty, game.questions, now=_now(request))
    return _view(repo, repo.get_session(row_id), game)


@router.get("/sessions/{session_id}", response_model=SessionOut, summary="Current state of a session",
            responses={404: {"description": "session_not_found"}, 410: {"description": "session_expired"}})
def get_session(session_id: SessionId, request: Request) -> SessionOut:
    """The Session, to resume after a page reload."""
    repo = _repo(request)
    session = _load(request, session_id)
    return _view(repo, session, _restore(repo, session))


@router.post("/sessions/{session_id}/guesses", response_model=GuessOut, summary="Submit a guess",
             responses={404: {"description": "session_not_found"},
                        409: {"description": "session_finished or question_mismatch"},
                        410: {"description": "session_expired"},
                        422: {"description": "invalid_guess (nothing consumed) or validation_error"}})
def submit_guess(session_id: SessionId, body: GuessIn, request: Request) -> GuessOut:
    """Scores the guess against a fresh measurement and reveals the real value."""
    with _session_turn(session_id):
        return _score_guess(session_id, body, request)


def _score_guess(session_id: str, body: GuessIn, request: Request) -> GuessOut:
    """One guess, from reading the session to storing the round."""
    repo = _repo(request)
    session = _load(request, session_id)
    game = _restore(repo, session)
    if game.finished:
        raise ApiError(409, "session_finished", f"session {session_id} has no questions left")
    current = game.current_question
    if body.question != current.value:
        raise ApiError(409, "question_mismatch", f"the current question is {current.value}",
                       details={"current": current.value})
    try:
        validate_guess(current, body.value)  # before measuring: an invalid guess consumes nothing
    except InvalidGuessError as error:
        allowed = DEFAULT_CONFIG.input_ranges[current.quantity]
        raise ApiError(422, "invalid_guess", str(error),
                       details={"min": allowed.minimum, "max": allowed.maximum, "step": allowed.step}) from None

    measurement = request.app.state.measurer.measure(current)
    result = game.play(body.value, measurement.value if measurement else None)
    repo.record_round(session.id, result, now=_now(request))
    if game.finished:
        session = repo.finish_session(session.id, now=_now(request))
    link = getattr(request.app.state, "mqtt", None)
    if link is not None:
        link.publish_feedback(_feedback(result))
    return GuessOut(result=_result(result), session=_view(repo, session, game))


@router.get("/leaderboard", response_model=Leaderboard, summary="Leaderboard")
def leaderboard(
    request: Request,
    scope: Annotated[Literal["all", "spot"], Query(description="`spot`: the station's current spot")] = "all",
    period: Annotated[Literal["all_time", "today"], Query(description="`today`: Europe/Madrid day")] = "all_time",
    nickname: Annotated[str | None, Query(pattern=NICKNAME_PATTERN, description="Adds the player's entry in `me`")] = None,
) -> Leaderboard:
    """Best finished session of each player, by total, then Nature Whisperer
    rounds, then the earlier finish. At most 10 entries."""
    repo = _repo(request)
    now = _now(request)
    repo.abandon_stale_sessions(now=now)
    spot = repo.get_spot(request.app.state.settings.spot_id) if scope == "spot" else None
    since, until = day_bounds(now.astimezone(LOCAL_TZ).date()) if period == "today" else (None, None)
    spot_id = spot.id if spot else None
    entries = repo.leaderboard(spot_id=spot_id, since=since, until=until, limit=10)
    me = repo.leaderboard_position(nickname, spot_id=spot_id, since=since, until=until) if nickname else None
    return Leaderboard(
        scope=scope, period=period, spot=SpotOut(id=spot.id, name=spot.name) if spot else None,
        entries=[_row(e) for e in entries], me=_row(me) if me else None,
    )


@router.get("/players/{nickname}/history", response_model=PlayerHistory, summary="A player's history")
def player_history(
    request: Request,
    nickname: Annotated[str, Path(pattern=NICKNAME_PATTERN, description="Any capitalisation")],
) -> PlayerHistory:
    """The latest sessions of a player, newest first, and the totals over all the
    finished ones. A nickname that never played has an empty history."""
    repo = _repo(request)
    repo.abandon_stale_sessions(now=_now(request))
    try:
        nickname = repo.get_player(nickname).nickname  # the spelling first used
    except NotFoundError:
        pass
    stats = repo.player_stats(nickname)
    spots = {spot.id: SpotOut(id=spot.id, name=spot.name) for spot in repo.list_spots()}
    return PlayerHistory(
        nickname=nickname, games_finished=stats.games_finished, best_total=stats.best_total,
        best_streak=stats.best_streak, whisperer_count=stats.whisperer_count,
        sessions=[_history_session(session, spots[session.spot_id])
                  for session in repo.player_history(nickname, limit=HISTORY_LIMIT)],
    )
