"""Tests of the game endpoints (#27) against docs/api-contract.md."""

import json
import random
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.measure import Measurement
from game import Difficulty, GameSession, Question
from storage import Spot

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
T, H, L, DO, DY = (Question.TEMPERATURE, Question.HUMIDITY, Question.LIGHT,
                   Question.DISTANCE_OBJECT, Question.DISTANCE_YOU)

# Real values the station "measures"; distinctive numbers so a leak is easy to spot.
ACTUAL = {"temperature": 18.0, "humidity": 65.0, "light": 1000.0, "distance": 120.0}
# The Normal session of docs/game-design.md: total 240 with this exact order.
DOC_ORDER = [T, H, L, DO]
DOC_GUESSES = {"temperature": 19.0, "humidity": 64, "light": 1100, "distance_object": 150}
PERFECT = {"temperature": 18.0, "humidity": 65, "light": 1000, "distance_object": 120, "distance_you": 120}


class FakeMeasurer:
    def __init__(self):
        self.values = dict(ACTUAL)
        self.calls = []

    def measure(self, question):
        self.calls.append(question)
        value = self.values.get(question.quantity.value)
        return None if value is None else Measurement(value, NOW)


class FakeReadings:
    def latest(self, station, since):
        return {}

    def history(self, *args):
        return []

    def daily(self, *args):
        return []

    def close(self):
        pass


def seed_for(difficulty, order):
    """A random seed whose drawn question order is `order`."""
    for seed in range(10_000):
        if GameSession(difficulty, rng=random.Random(seed)).questions == order:
            return seed
    raise AssertionError("no seed found")


@pytest.fixture
def measurer():
    return FakeMeasurer()


@pytest.fixture
def client(tmp_path, measurer):
    settings = Settings(_env_file=None, game_db_path=str(tmp_path / "game.db"), influxdb_url="",
                        mqtt_host="", spot_id="dona-casilda")
    app = create_app(settings, readings_store=FakeReadings(), measurer=measurer)
    with TestClient(app) as test_client:
        app.state.clock = lambda: NOW
        app.state.repo.upsert_spot(Spot("dona-casilda", "Parque de Doña Casilda", 43.2658, -2.9416))
        yield test_client


def start(client, nickname="Ane", difficulty="normal", order=None):
    if order:
        client.app.state.rng = random.Random(seed_for(Difficulty(difficulty), order))
    response = client.post("/api/sessions", json={"nickname": nickname, "difficulty": difficulty})
    assert response.status_code == 201, response.text
    return response.json()


def guess(client, session, guesses):
    question = session["question"]["id"]
    response = client.post(f"/api/sessions/{session['id']}/guesses",
                           json={"question": question, "value": guesses[question]})
    assert response.status_code == 200, response.text
    return response.json()


def play_all(client, session, guesses):
    while session["status"] == "in_progress":
        session = guess(client, session, guesses)["session"]
    return session


# --- POST /api/sessions -----------------------------------------------------------------------------


def test_start_session_has_the_contract_shape(client):
    session = start(client, order=DOC_ORDER)
    assert set(session) == {"id", "nickname", "difficulty", "spot", "status", "hints", "started_at",
                            "expires_at", "round", "rounds_total", "total", "streak", "question", "summary"}
    assert len(session["id"]) == 8 and int(session["id"], 16) >= 0   # opaque hex id
    assert session["spot"] == {"id": "dona-casilda", "name": "Parque de Doña Casilda"}
    assert (session["status"], session["round"], session["rounds_total"]) == ("in_progress", 1, 4)
    assert session["started_at"] == "2026-12-01T10:00:00.000Z"
    assert session["expires_at"] == "2026-12-01T10:15:00.000Z"
    assert session["question"] == {"id": "temperature", "quantity": "temperature", "unit": "°C",
                                   "min": -20, "max": 50, "step": 0.5}
    assert session["summary"] is None and session["hints"] is False


def test_question_units_follow_the_contract(client):
    session = start(client, order=[H, T, L, DO])
    assert session["question"]["unit"] == "% RH"


def test_nickname_keeps_its_first_spelling(client):
    start(client, nickname="Ane")
    assert start(client, nickname="ANE")["nickname"] == "Ane"


@pytest.mark.parametrize(
    "body, field",
    [({"nickname": "ab", "difficulty": "normal"}, "nickname"),
     ({"nickname": "with space", "difficulty": "normal"}, "nickname"),
     ({"nickname": "Ane", "difficulty": "extreme"}, "difficulty"),
     ({"nickname": "Ane"}, "difficulty")],
)
def test_invalid_session_body_is_validation_error(client, body, field):
    response = client.post("/api/sessions", json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error" and error["details"]["field"] == field


def test_easy_level_has_hints(client):
    assert start(client, difficulty="easy")["hints"] is True


# --- A whole session ------------------------------------------------------------------------------------


def test_doc_session_through_the_api(client):
    session = start(client, order=DOC_ORDER)
    results = []
    while session["status"] == "in_progress":
        response = guess(client, session, DOC_GUESSES)
        results.append(response["result"])
        session = response["session"]
    assert [r["points"] for r in results] == [50, 110, 80, 0]
    assert results[1] == {"question": "humidity", "guess": 64, "actual": 65, "unit": "% RH", "void": False,
                          "base_score": 90, "hit": True, "whisperer": True, "streak": 2,
                          "multiplier": 1.0, "bonus": 20, "points": 110}
    assert session["status"] == "finished" and session["question"] is None
    assert session["round"] == 4 and session["total"] == 240
    summary = session["summary"]
    assert (summary["total"], summary["whisperer_count"], summary["best_streak"]) == (240, 1, 3)
    assert summary["rounds"] == results


def test_resume_after_a_reload(client):
    session = start(client, order=DOC_ORDER)
    after_one = guess(client, session, DOC_GUESSES)["session"]
    resumed = client.get(f"/api/sessions/{session['id']}").json()
    assert resumed == after_one
    assert resumed["round"] == 2 and resumed["question"]["id"] == "humidity" and resumed["streak"] == 1


def test_finished_session_can_still_be_read(client):
    session = play_all(client, start(client, order=DOC_ORDER), DOC_GUESSES)
    client.app.state.clock = lambda: NOW + timedelta(hours=2)
    assert client.get(f"/api/sessions/{session['id']}").json()["status"] == "finished"


# --- The secret ------------------------------------------------------------------------------------------------


def test_real_value_is_never_sent_before_the_guess(client, measurer):
    measurer.values = {"temperature": 17.3, "humidity": 61.7, "light": 4321.9, "distance": 133.7}
    secrets = [str(v) for v in measurer.values.values()]
    session = start(client, order=DOC_ORDER)
    for response in [client.get(f"/api/sessions/{session['id']}"), client.get("/api/leaderboard")]:
        assert "actual" not in json.dumps(response.json())
        for secret in secrets:
            assert secret not in response.text
    assert "actual" not in json.dumps(session)
    assert measurer.calls == []                           # nothing measured before the guess
    reveal = guess(client, session, {"temperature": 18.0})
    assert reveal["result"]["actual"] == 17.3
    assert measurer.calls == [T]                          # measured when the guess arrived


def test_value_is_measured_when_the_guess_arrives(client, measurer):
    session = start(client, order=DOC_ORDER)
    measurer.values["temperature"] = 25.0                 # conditions changed after the question
    assert guess(client, session, {"temperature": 25.0})["result"]["base_score"] == 100


# --- Errors of the contract ------------------------------------------------------------------------------------


def test_unknown_session_is_404(client):
    for response in [client.get("/api/sessions/deadbeef"),
                     client.post("/api/sessions/deadbeef/guesses", json={"question": "light", "value": 1})]:
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "session_not_found"


def test_expired_session_is_410(client):
    session = start(client)
    client.app.state.clock = lambda: NOW + timedelta(minutes=16)
    for response in [client.get(f"/api/sessions/{session['id']}"),
                     client.post(f"/api/sessions/{session['id']}/guesses",
                                 json={"question": session["question"]["id"], "value": 1})]:
        assert response.status_code == 410
        assert response.json()["error"]["code"] == "session_expired"


def test_guess_on_finished_session_is_409(client):
    session = play_all(client, start(client, order=DOC_ORDER), DOC_GUESSES)
    response = client.post(f"/api/sessions/{session['id']}/guesses", json={"question": "light", "value": 1})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "session_finished"


def test_double_tap_is_question_mismatch(client):
    session = start(client, order=DOC_ORDER)
    body = {"question": "temperature", "value": 18.0}
    assert client.post(f"/api/sessions/{session['id']}/guesses", json=body).status_code == 200
    second = client.post(f"/api/sessions/{session['id']}/guesses", json=body)
    assert second.status_code == 409
    assert second.json()["error"] == {
        **second.json()["error"], "code": "question_mismatch", "details": {"current": "humidity"}}
    assert client.get(f"/api/sessions/{session['id']}").json()["round"] == 2


@pytest.mark.parametrize("value", [99, 18.3, -21])
def test_invalid_guess_is_422_and_consumes_nothing(client, measurer, value):
    session = start(client, order=DOC_ORDER)
    response = client.post(f"/api/sessions/{session['id']}/guesses",
                           json={"question": "temperature", "value": value})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_guess" and error["details"] == {"min": -20, "max": 50, "step": 0.5}
    assert measurer.calls == []
    assert client.get(f"/api/sessions/{session['id']}").json()["round"] == 1


@pytest.mark.parametrize("value", ["18", None, True])
def test_non_number_value_is_validation_error(client, value):
    session = start(client, order=DOC_ORDER)
    response = client.post(f"/api/sessions/{session['id']}/guesses",
                           json={"question": "temperature", "value": value})
    assert response.status_code == 422
    assert response.json()["error"]["details"]["field"] == "value"


def test_unmeasurable_value_is_a_void_round_not_an_error(client, measurer):
    measurer.values["temperature"] = None
    session = start(client, order=DOC_ORDER)
    result = guess(client, session, DOC_GUESSES)["result"]
    assert result["void"] is True and result["actual"] is None and result["points"] == 0


def test_distance_you_is_measured_at_its_guess(client, measurer):
    session = start(client, difficulty="hard", order=[T, H, L, DO, DY])
    for _ in range(4):
        session = guess(client, session, PERFECT)["session"]
    assert session["question"]["id"] == "distance_you"
    measurer.values["distance"] = 52.0                    # the player stands in place
    result = guess(client, session, {"distance_you": 50})
    assert result["result"]["actual"] == 52.0 and result["session"]["status"] == "finished"


# --- Feedback to the station ------------------------------------------------------------------------------------


class FakeLink:
    def __init__(self):
        self.feedback = []
        self.station_state = "online"

    def publish_feedback(self, result):
        self.feedback.append(result)

    def stop(self):
        pass


def test_each_guess_publishes_feedback(client, measurer):
    link = client.app.state.mqtt = FakeLink()
    session = start(client, order=DOC_ORDER)
    measurer.values["light"] = None                       # round 3 void
    play_all(client, session, DOC_GUESSES)
    assert link.feedback == ["hit", "whisperer", "void", "miss"]


# --- GET /api/leaderboard ------------------------------------------------------------------------------------------


def test_leaderboard_shape_order_and_me(client):
    play_all(client, start(client, nickname="Ane", order=DOC_ORDER), PERFECT)        # 520
    play_all(client, start(client, nickname="Bea", order=DOC_ORDER), DOC_GUESSES)    # 240
    board = client.get("/api/leaderboard?nickname=bea").json()
    assert (board["scope"], board["period"], board["spot"]) == ("all", "all_time", None)
    assert board["entries"][0] == {"position": 1, "nickname": "Ane", "total": 520, "whisperer_count": 4,
                                   "best_streak": 4, "difficulty": "normal",
                                   "finished_at": "2026-12-01T10:00:00.000Z"}
    assert board["me"]["position"] == 2 and board["me"]["nickname"] == "Bea"


def test_leaderboard_scope_spot_and_today(client):
    play_all(client, start(client, order=DOC_ORDER), PERFECT)
    spot = client.get("/api/leaderboard?scope=spot&period=today").json()
    assert spot["spot"] == {"id": "dona-casilda", "name": "Parque de Doña Casilda"}
    assert len(spot["entries"]) == 1
    client.app.state.clock = lambda: NOW + timedelta(days=1)
    assert client.get("/api/leaderboard?period=today").json()["entries"] == []


def test_leaderboard_has_at_most_ten_entries(client):
    for i in range(12):
        play_all(client, start(client, nickname=f"player{i:02d}", order=DOC_ORDER), DOC_GUESSES)
    board = client.get("/api/leaderboard?nickname=player11").json()
    assert len(board["entries"]) == 10 and board["me"]["position"] == 12


def test_me_is_null_without_a_finished_session(client):
    start(client, nickname="Ane")
    assert client.get("/api/leaderboard?nickname=Ane").json()["me"] is None


@pytest.mark.parametrize("query", ["scope=world", "period=week", "nickname=a"])
def test_invalid_leaderboard_query_is_422(client, query):
    assert client.get(f"/api/leaderboard?{query}").status_code == 422


# --- GET /api/players/{nickname}/history ----------------------------------------------------------------------------


def test_history_lists_the_sessions_newest_first_with_totals(client):
    play_all(client, start(client, nickname="Ane", order=DOC_ORDER), PERFECT)        # 520
    client.app.state.clock = lambda: NOW + timedelta(minutes=1)
    play_all(client, start(client, nickname="ane", order=DOC_ORDER), DOC_GUESSES)    # 240
    play_all(client, start(client, nickname="Bea", order=DOC_ORDER), PERFECT)

    history = client.get("/api/players/ANE/history").json()

    assert {key: history[key] for key in history if key != "sessions"} == {
        "nickname": "Ane", "games_finished": 2, "best_total": 520, "best_streak": 4, "whisperer_count": 5}
    assert [s["total"] for s in history["sessions"]] == [240, 520]
    assert history["sessions"][1] == {
        "status": "finished", "difficulty": "normal",
        "spot": {"id": "dona-casilda", "name": "Parque de Doña Casilda"},
        "started_at": "2026-12-01T10:00:00.000Z", "finished_at": "2026-12-01T10:00:00.000Z",
        "total": 520, "whisperer_count": 4, "best_streak": 4}


def test_history_never_gives_away_the_id_of_a_session(client):
    session = start(client, nickname="Ane", order=DOC_ORDER)
    response = client.get("/api/players/Ane/history")
    assert session["id"] not in response.text
    assert "id" not in response.json()["sessions"][0]


def test_unfinished_sessions_have_no_score_and_do_not_count(client):
    guess(client, start(client, nickname="Ane", order=DOC_ORDER), PERFECT)

    for later, status in [(timedelta(minutes=1), "in_progress"), (timedelta(minutes=16), "abandoned")]:
        client.app.state.clock = lambda later=later: NOW + later
        history = client.get("/api/players/Ane/history").json()
        [session] = history["sessions"]
        assert session["status"] == status
        assert [session[k] for k in ("finished_at", "total", "whisperer_count", "best_streak")] == [None] * 4
        assert (history["games_finished"], history["best_total"], history["whisperer_count"]) == (0, 0, 0)


def test_history_lists_twenty_sessions_but_totals_count_them_all(client):
    for _ in range(22):
        play_all(client, start(client, nickname="Ane", order=DOC_ORDER), DOC_GUESSES)
    history = client.get("/api/players/Ane/history").json()
    assert (len(history["sessions"]), history["games_finished"]) == (20, 22)


def test_history_of_a_new_nickname_is_empty(client):
    assert client.get("/api/players/Nobody/history").json() == {
        "nickname": "Nobody", "games_finished": 0, "best_total": 0, "best_streak": 0,
        "whisperer_count": 0, "sessions": []}


def test_history_with_an_invalid_nickname_is_422(client):
    response = client.get("/api/players/a/history")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- OpenAPI --------------------------------------------------------------------------------------------------------


def test_openapi_has_the_contract_endpoints_and_examples(client):
    spec = client.get("/openapi.json").json()
    for path in ["/api/sessions", "/api/sessions/{session_id}", "/api/sessions/{session_id}/guesses",
                 "/api/leaderboard", "/api/players/{nickname}/history"]:
        assert path in spec["paths"], path
    for name in ["SessionOut", "SessionIn", "GuessIn", "GuessOut", "Leaderboard", "PlayerHistory"]:
        assert spec["components"]["schemas"][name].get("examples"), name
