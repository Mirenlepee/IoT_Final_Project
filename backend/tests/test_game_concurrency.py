"""Requests that arrive at the same time: several phones, or the same guess twice.

FastAPI runs the endpoints in a pool of threads, so the repository and the guess
endpoint have to hold up when their calls overlap.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.measure import Measurement
from storage import Spot

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
ACTUAL = {"temperature": 18.0, "humidity": 65.0, "light": 1000.0, "distance": 120.0}
PLAYERS = 12


class Measurer:
    """Answers with fixed values; ``delay`` keeps two requests inside at once."""

    def __init__(self):
        self.delay = 0.0
        self.calls = 0

    def measure(self, question):
        self.calls += 1
        time.sleep(self.delay)
        return Measurement(ACTUAL[question.quantity.value], NOW)


class NoReadings:
    def latest(self, station, since):
        return {}

    def history(self, *args):
        return []

    def daily(self, *args):
        return []

    def close(self):
        pass


@pytest.fixture
def measurer():
    return Measurer()


@pytest.fixture
def client(tmp_path, measurer):
    settings = Settings(_env_file=None, game_db_path=str(tmp_path / "game.db"), influxdb_url="",
                        mqtt_host="", spot_id="dona-casilda", log_level="CRITICAL")
    app = create_app(settings, readings_store=NoReadings(), measurer=measurer)
    with TestClient(app) as test_client:
        app.state.repo.upsert_spot(Spot("dona-casilda", "Parque de Doña Casilda", 43.2658, -2.9416))
        yield test_client


def start(client, nickname):
    response = client.post("/api/sessions", json={"nickname": nickname, "difficulty": "normal"})
    assert response.status_code == 201, response.text
    return response.json()


def send_guess(client, session):
    question = session["question"]
    value = ACTUAL[question["quantity"]]
    return client.post(f"/api/sessions/{session['id']}/guesses",
                       json={"question": question["id"], "value": value})


def play(client, nickname):
    session = start(client, nickname)
    while session["status"] == "in_progress":
        response = send_guess(client, session)
        assert response.status_code == 200, response.text
        session = response.json()["session"]
        resumed = client.get(f"/api/sessions/{session['id']}")
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["total"] == session["total"]
    return session


def test_many_players_at_the_same_time(client):
    nicknames = [f"player_{i:02d}" for i in range(PLAYERS * 3)]
    with ThreadPoolExecutor(PLAYERS) as pool:
        sessions = list(pool.map(lambda name: play(client, name), nicknames))
    assert [s["nickname"] for s in sessions] == nicknames
    assert all(len(s["summary"]["rounds"]) == 4 for s in sessions)
    assert client.get("/health").json()["checks"]["database"]["status"] == "ok"


@pytest.mark.parametrize("attempt", range(5))
def test_the_same_guess_sent_twice_scores_once(client, measurer, attempt):
    measurer.delay = 0.1
    session = start(client, f"double_{attempt}")
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: send_guess(client, session), range(2)))
    assert sorted(r.status_code for r in replies) == [200, 409], [r.text for r in replies]
    refused = next(r for r in replies if r.status_code == 409)
    assert refused.json()["error"]["code"] == "question_mismatch"
    assert measurer.calls == 1
    after = client.get(f"/api/sessions/{session['id']}")
    assert after.status_code == 200, after.text
    assert after.json()["round"] == 2


def test_a_slow_measurement_does_not_hold_up_other_players(client, measurer):
    measuring, release = threading.Event(), threading.Event()
    answer = measurer.measure

    def first_call_is_slow(question):
        if not measuring.is_set():
            measuring.set()
            assert release.wait(5), "the other player was blocked behind this measurement"
        return answer(question)

    measurer.measure = first_call_is_slow
    slow, quick = start(client, "slow_one"), start(client, "quick_one")
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(send_guess, client, slow)
        assert measuring.wait(5)
        try:
            assert send_guess(client, quick).status_code == 200
            assert not waiting.done()
        finally:
            release.set()
        assert waiting.result().status_code == 200
