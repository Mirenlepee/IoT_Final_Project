from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.readings_store import ReadingsUnavailable
from game import Difficulty, GameSession, Question
from storage import Spot

DAY = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FakeReadingsStore:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def latest(self, station, since):
        return {}

    def history(self, *args):
        return []

    def daily(self, spot, start, stop):
        self.calls.append((spot, start, stop))
        if self.fail:
            raise ReadingsUnavailable("connection refused")
        return [
            {"_field": "temperature", "_value": 10, "_time": start},
            {"_field": "temperature", "_value": 14, "_time": start + timedelta(hours=1)},
            {"_field": "humidity", "_value": None, "_time": start},
        ]

    def close(self):
        pass


def test_daily_report_combines_spot_readings_and_game_rounds(tmp_path):
    readings = FakeReadingsStore()
    settings = Settings(
        _env_file=None,
        game_db_path=str(tmp_path / "game.db"),
        influxdb_url="",
        mqtt_host="",
    )
    with TestClient(create_app(settings, readings_store=readings)) as client:
        repo = client.app.state.repo
        repo.upsert_spot(Spot("dona-casilda", "Doña Casilda", 43.26, -2.94), now=DAY)
        player = repo.get_or_create_player("ane", now=DAY)
        order = [
            Question.LIGHT,
            Question.TEMPERATURE,
            Question.HUMIDITY,
            Question.DISTANCE_OBJECT,
        ]
        game = GameSession(Difficulty.NORMAL, order=order)
        session_id = repo.create_session(
            player.id, "dona-casilda", Difficulty.NORMAL, order, now=DAY
        )
        repo.record_round(session_id, game.play(5000, 1000), now=DAY + timedelta(minutes=1))
        repo.record_round(session_id, game.play(18, 18), now=DAY + timedelta(minutes=2))
        repo.record_round(session_id, game.play(65, 65), now=DAY + timedelta(minutes=3))
        repo.record_round(session_id, game.play(120, 120), now=DAY + timedelta(minutes=4))
        repo.finish_session(session_id, now=DAY + timedelta(minutes=5))

        response = client.get(
            "/api/reports/daily",
            params={"spot": "dona-casilda", "day": DAY.date().isoformat()},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["spot"] == "dona-casilda"
    assert body["day"] == "2026-12-01"
    assert body["readings"]["temperature"] == {
        "count": 2,
        "mean": 12,
        "median": 12,
        "min": 10.0,
        "max": 14.0,
        "trend_per_hour": 4.0,
    }
    assert body["game"][0] == {
        "quantity": "light",
        "mean_misjudgement": 100.0,
        "count": 1,
    }
    assert {row["quantity"] for row in body["game"]} == {
        "light", "temperature", "humidity", "distance"
    }
    assert readings.calls == [(
        "dona-casilda",
        DAY,
        DAY + timedelta(days=1),
    )]


def test_daily_report_rejects_invalid_spot_id(tmp_path):
    settings = Settings(
        _env_file=None,
        game_db_path=str(tmp_path / "game.db"),
        influxdb_url="",
        mqtt_host="",
    )
    with TestClient(create_app(settings, readings_store=FakeReadingsStore())) as client:
        response = client.get("/api/reports/daily", params={"spot": 'x") |> drop()'})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_daily_report_returns_service_unavailable_when_influx_is_down(tmp_path):
    settings = Settings(
        _env_file=None,
        game_db_path=str(tmp_path / "game.db"),
        influxdb_url="",
        mqtt_host="",
    )
    with TestClient(create_app(settings, readings_store=FakeReadingsStore(fail=True))) as client:
        response = client.get("/api/reports/daily", params={"spot": "dona-casilda"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "readings_unavailable"
