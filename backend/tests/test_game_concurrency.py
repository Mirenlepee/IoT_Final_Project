"""Requests that arrive at the same time, from several phones.

FastAPI runs the endpoints in a pool of threads, so the repository has to hold
up when its calls overlap.
"""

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
