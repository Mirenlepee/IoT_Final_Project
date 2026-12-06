"""Tests of GET /api/spots (#34): conditions per spot and best score, with a fake store."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.readings_store import LatestValue, ReadingsUnavailable, latest_by_spot_query
from game import Difficulty, GameSession, Question
from storage import Spot

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
ORDER = [Question.LIGHT, Question.TEMPERATURE, Question.HUMIDITY, Question.DISTANCE_OBJECT]


class FakeStore:
    """Only what /api/spots needs: the latest values of every spot."""

    def __init__(self, by_spot=None, fail=False):
        self.by_spot = by_spot or {}
        self.fail = fail
        self.since = None

    def latest_by_spot(self, since):
        self.since = since
        if self.fail:
            raise ReadingsUnavailable("connection refused")
        return {spot: {s: v for s, v in values.items() if v.ts >= since}
                for spot, values in self.by_spot.items()}

    def close(self):
        pass


def reading(spot, minutes_ago=0, simulated=False, **values):
    """The latest value of each given sensor at ``spot``, taken ``minutes_ago`` before NOW."""
    return {sensor: LatestValue(sensor, value, NOW - timedelta(minutes=minutes_ago), spot, simulated)
            for sensor, value in values.items()}


GOOD = {"temperature": 18.0, "humidity": 60.0, "light": 20_000.0}
COLD = {"temperature": 2.0, "humidity": 60.0, "light": 20_000.0}


@pytest.fixture
def client_for(tmp_path):
    clients = []

    def build(store):
        settings = Settings(_env_file=None, game_db_path=str(tmp_path / "game.db"), influxdb_url="",
                            mqtt_host="", spot_id="dona-casilda")
        client = TestClient(create_app(settings, readings_store=store))
        client.__enter__()
        client.app.state.clock = lambda: NOW
        repo = client.app.state.repo
        repo.upsert_spot(Spot("dona-casilda", "Doña Casilda", 43.2657, -2.9415), now=NOW)
        repo.upsert_spot(Spot("europa", "Parque Europa", 43.2538, -2.9047), now=NOW)
        repo.upsert_spot(Spot("miribilla", "Parque Miribilla", 43.2528, -2.9278), now=NOW)
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


def finish_game(repo, spot, nickname, guesses, now=NOW):
    """A finished game at ``spot``; each guess is (guess, actual) for the four questions."""
    player = repo.get_or_create_player(nickname, now=now)
    session_id = repo.create_session(player.id, spot, Difficulty.NORMAL, ORDER, now=now)
    game = GameSession(Difficulty.NORMAL, order=ORDER)
    for minute, (guess, actual) in enumerate(guesses, start=1):
        repo.record_round(session_id, game.play(guess, actual), now=now + timedelta(minutes=minute))
    repo.finish_session(session_id, now=now + timedelta(minutes=5))


def by_id(body):
    return {spot["id"]: spot for spot in body["spots"]}


def test_two_spots_with_live_data_each_get_their_own_verdict(client_for):
    store = FakeStore({
        "dona-casilda": reading("dona-casilda", **GOOD),
        "europa": reading("europa", minutes_ago=1, simulated=True, **COLD),
    })
    body = client_for(store).get("/api/spots").json()

    assert body["readings_available"] is True
    spots = by_id(body)
    assert spots["dona-casilda"]["conditions"] == {"level": "good", "ts": "2026-12-01T10:00:00.000Z",
                                                   "simulated": False}
    assert spots["europa"]["conditions"] == {"level": "poor", "ts": "2026-12-01T09:59:00.000Z",
                                             "simulated": True}


def test_a_spot_without_readings_is_unknown_and_has_no_time(client_for):
    spots = by_id(client_for(FakeStore({"dona-casilda": reading("dona-casilda", **GOOD)})).get("/api/spots").json())

    assert spots["miribilla"]["conditions"] == {"level": "unknown", "ts": None, "simulated": False}


def test_stale_values_are_not_used_but_their_time_is_reported(client_for):
    # Older than READINGS_STALE_AFTER_S (5 min), but inside the 24 h window.
    store = FakeStore({"europa": reading("europa", minutes_ago=30, **GOOD)})
    spots = by_id(client_for(store).get("/api/spots").json())

    assert spots["europa"]["conditions"] == {"level": "unknown", "ts": "2026-12-01T09:30:00.000Z",
                                             "simulated": False}


def test_simulated_flag_follows_only_the_values_used(client_for):
    # A stale simulated value must not mark a verdict built from real fresh ones.
    mixed = {**reading("europa", **GOOD),
             "light": LatestValue("light", 20_000.0, NOW - timedelta(hours=2), "europa", True)}
    spots = by_id(client_for(FakeStore({"europa": mixed})).get("/api/spots").json())

    assert spots["europa"]["conditions"]["level"] == "good"
    assert spots["europa"]["conditions"]["simulated"] is False


def test_the_current_spot_is_marked(client_for):
    spots = by_id(client_for(FakeStore()).get("/api/spots").json())

    assert [id_ for id_, spot in spots.items() if spot["current"]] == ["dona-casilda"]


def test_spots_have_their_position_and_are_ordered_by_name(client_for):
    body = client_for(FakeStore()).get("/api/spots").json()

    assert [s["name"] for s in body["spots"]] == ["Doña Casilda", "Parque Europa", "Parque Miribilla"]
    assert body["spots"][0]["lat"] == pytest.approx(43.2657)
    assert body["spots"][0]["lon"] == pytest.approx(-2.9415)


def test_best_score_is_the_best_finished_game_of_that_spot(client_for):
    client = client_for(FakeStore())
    repo = client.app.state.repo
    perfect = [(5000, 5000), (18, 18), (65, 65), (120, 120)]
    poor = [(100, 5000), (30, 18), (10, 65), (400, 120)]
    finish_game(repo, "dona-casilda", "ane", poor)
    finish_game(repo, "dona-casilda", "miren", perfect)
    finish_game(repo, "europa", "luca", poor)
    # An unfinished game counts for nothing.
    player = repo.get_or_create_player("xabi", now=NOW)
    repo.create_session(player.id, "miribilla", Difficulty.NORMAL, ORDER, now=NOW)

    spots = by_id(client.get("/api/spots").json())

    assert spots["dona-casilda"]["best_score"]["nickname"] == "miren"
    assert spots["dona-casilda"]["best_score"]["difficulty"] == "normal"
    assert spots["dona-casilda"]["best_score"]["total"] > spots["europa"]["best_score"]["total"]
    assert spots["europa"]["best_score"]["nickname"] == "luca"
    assert spots["miribilla"]["best_score"] is None


def test_the_spots_survive_an_influxdb_outage(client_for):
    body = client_for(FakeStore(fail=True)).get("/api/spots").json()

    assert body["readings_available"] is False
    assert len(body["spots"]) == 3
    assert all(s["conditions"] == {"level": "unknown", "ts": None, "simulated": False}
               for s in body["spots"])


def test_looks_back_as_far_as_the_latest_readings_window(client_for):
    store = FakeStore()
    client_for(store).get("/api/spots")

    assert store.since == NOW - timedelta(hours=24)


def test_spots_are_in_the_openapi_document_with_an_example(client_for):
    spec = client_for(FakeStore()).get("/openapi.json").json()

    assert "/api/spots" in spec["paths"]
    assert spec["components"]["schemas"]["SpotList"]["examples"]


def test_latest_by_spot_query_covers_every_spot_and_picks_the_newest():
    flux = latest_by_spot_query("sensor-data", NOW)

    assert 'from(bucket: "sensor-data")' in flux
    assert 'range(start: time(v: "2026-12-01T10:00:00.000Z"))' in flux
    assert "r.device" not in flux  # any station that was at the spot counts
    assert 'group(columns: ["location", "_field"])' in flux
    assert "last()" in flux and "limit(n: 1)" in flux
    for sensor in ("temperature", "humidity", "light", "distance"):
        assert f'r._field == "{sensor}"' in flux
