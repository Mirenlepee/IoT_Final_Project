"""Tests of GET /api/external (#37): forecast, air quality and the comparison with the station."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.external_data import AirQuality, Cached, ExternalData, Forecast
from app.main import create_app
from app.readings_store import LatestValue, ReadingsUnavailable
from storage import Spot

NOW = datetime(2026, 12, 10, 11, 40, tzinfo=timezone.utc)
FORECAST = Forecast(ts=datetime(2026, 12, 10, 11, 30, tzinfo=timezone.utc),
                    temperature=13.4, humidity=70.0, uv_index=1.25)
AIR = AirQuality(ts=datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc), index="Muy buena",
                 station_id="60", station_name="Mazarredo", distance_km=0.56)


FRESH_FORECAST, FRESH_AIR = Cached(FORECAST, False), Cached(AIR, False)


class FakeExternal:
    """Answers what it is given, like ExternalData does after its cache."""

    def __init__(self, forecast=FRESH_FORECAST, air=FRESH_AIR):
        self._forecast, self._air = forecast, air
        self.asked = []

    def forecast(self, lat, lon):
        self.asked.append(("forecast", lat, lon))
        return self._forecast

    def air_quality(self, lat, lon):
        self.asked.append(("air", lat, lon))
        return self._air


class FakeStore:
    """The latest station values, or an InfluxDB that is down."""

    def __init__(self, values=None, fail=False):
        self.values, self.fail = values, fail

    def latest(self, station, since):
        if self.fail:
            raise ReadingsUnavailable("connection refused")
        return self.values or {}

    def close(self):
        pass


def station_values(temperature=14.1, humidity=68.0, minutes_ago=0, simulated=False):
    ts = NOW - timedelta(minutes=minutes_ago)
    return {"temperature": LatestValue("temperature", temperature, ts, "dona-casilda", simulated),
            "humidity": LatestValue("humidity", humidity, ts, "dona-casilda", simulated)}


@pytest.fixture
def client_for(tmp_path):
    clients = []

    def build(external, store=None):
        settings = Settings(_env_file=None, game_db_path=str(tmp_path / "game.db"), influxdb_url="",
                            mqtt_host="", spot_id="dona-casilda")
        client = TestClient(create_app(settings, readings_store=store or FakeStore(station_values()),
                                       external_data=external))
        client.__enter__()
        client.app.state.clock = lambda: NOW
        repo = client.app.state.repo
        repo.upsert_spot(Spot("dona-casilda", "Doña Casilda", 43.2657, -2.9415), now=NOW)
        repo.upsert_spot(Spot("europa", "Parque Europa", 43.2538, -2.9047), now=NOW)
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


def test_the_answer_has_forecast_air_quality_and_comparison_with_their_sources(client_for):
    external = FakeExternal()
    body = client_for(external).get("/api/external").json()
    assert body["spot"] == {"id": "dona-casilda", "name": "Doña Casilda"}
    assert external.asked[0][1:] == (43.2657, -2.9415)  # the spot of the station by default
    assert body["forecast"] == {
        "source": "Open-Meteo", "attribution": "Weather data by Open-Meteo.com",
        "ts": "2026-12-10T11:30:00.000Z", "stale": False,
        "temperature": 13.4, "humidity": 70.0, "uv_index": 1.25, "uv_level": "low",
    }
    assert body["air_quality"] == {
        "source": "Open Data Euskadi", "attribution": "Air quality: Open Data Euskadi",
        "ts": "2026-12-10T06:00:00.000Z", "stale": False, "index": "Muy buena", "level": "good",
        "station": {"id": "60", "name": "Mazarredo", "distance_km": 0.56},
    }
    assert body["comparison"] == {
        "temperature": {"station": 14.1, "forecast": 13.4, "difference": 0.7, "unit": "°C"},
        "humidity": {"station": 68.0, "forecast": 70.0, "difference": -2.0, "unit": "%"},
    }


def test_another_spot_has_its_own_forecast_and_no_comparison(client_for):
    external = FakeExternal()
    body = client_for(external).get("/api/external", params={"spot": "europa"}).json()
    assert body["spot"]["id"] == "europa"
    assert external.asked[0][1:] == (43.2538, -2.9047)
    assert body["forecast"] is not None and body["comparison"] is None  # the station is not there


def test_an_unknown_spot_is_a_404_in_the_common_error_format(client_for):
    response = client_for(FakeExternal()).get("/api/external", params={"spot": "nowhere"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert client_for(FakeExternal()).get("/api/external", params={"spot": "Not A Slug"}).status_code == 422


def test_sources_that_are_not_available_are_null_and_the_answer_is_still_200(client_for):
    response = client_for(FakeExternal(forecast=None, air=None)).get("/api/external")
    assert response.status_code == 200
    body = response.json()
    assert body["forecast"] is None and body["air_quality"] is None and body["comparison"] is None
    assert body["spot"]["id"] == "dona-casilda"


def test_with_no_internet_at_all_the_real_client_gives_a_200_with_nothing(client_for):
    def offline(request):
        raise httpx.ConnectError("no route to host")

    external = ExternalData(client=httpx.Client(transport=httpx.MockTransport(offline)), wait_s=2.0)
    try:
        response = client_for(external).get("/api/external")
    finally:
        external.close()
    assert response.status_code == 200
    assert response.json()["forecast"] is None and response.json()["air_quality"] is None


def test_a_stale_value_is_marked_and_not_compared(client_for):
    body = client_for(FakeExternal(forecast=Cached(FORECAST, True), air=Cached(AIR, True))).get("/api/external").json()
    assert body["forecast"]["stale"] is True and body["air_quality"]["stale"] is True
    assert body["comparison"] is None  # an old forecast against a new reading would mislead


@pytest.mark.parametrize("label, level", [("Muy buena", "good"), ("Regular", "fair"), ("Malo", "poor"),
                                          ("Etiqueta nueva", "unknown")])
def test_the_air_label_is_also_given_as_a_walk_level(client_for, label, level):
    air = Cached(AirQuality(AIR.ts, label, "60", "Mazarredo", 0.56), False)
    body = client_for(FakeExternal(air=air)).get("/api/external").json()
    assert body["air_quality"]["index"] == label and body["air_quality"]["level"] == level


def test_the_uv_level_is_null_without_a_uv_index(client_for):
    forecast = Cached(Forecast(FORECAST.ts, 13.4, 70.0, None), False)
    body = client_for(FakeExternal(forecast=forecast)).get("/api/external").json()
    assert body["forecast"]["uv_index"] is None and body["forecast"]["uv_level"] is None


@pytest.mark.parametrize("store", [
    FakeStore(fail=True),                                        # InfluxDB is down
    FakeStore({}),                                               # the station sent nothing
    FakeStore(station_values(minutes_ago=30)),                   # its last values are stale
    FakeStore(station_values(simulated=True)),                   # not real sensors: nothing to compare
])
def test_no_comparison_without_fresh_real_readings(client_for, store):
    response = client_for(FakeExternal(), store=store).get("/api/external")
    assert response.status_code == 200
    body = response.json()
    assert body["comparison"] is None
    assert body["forecast"] is not None  # the forecast itself does not depend on the station


def test_the_comparison_keeps_what_it_can(client_for):
    only_temperature = {"temperature": station_values()["temperature"]}
    body = client_for(FakeExternal(), store=FakeStore(only_temperature)).get("/api/external").json()
    assert body["comparison"]["temperature"]["difference"] == 0.7
    assert body["comparison"]["humidity"] is None


def test_the_game_does_not_need_the_external_data(client_for):
    client = client_for(FakeExternal(forecast=None, air=None))
    assert client.get("/health").status_code == 200
    started = client.post("/api/sessions", json={"nickname": "nina", "difficulty": "normal"})
    assert started.status_code == 201
