"""Tests of the readings endpoints (#26) with a fake store, plus the Flux queries."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.readings_store import (
    SENSORS,
    HistoryRow,
    LatestValue,
    ReadingsUnavailable,
    daily_query,
    history_query,
    latest_query,
)

NOW = datetime(2026, 11, 17, 10, 0, tzinfo=timezone.utc)


class FakeStore:
    """In-memory ReadingsStore: the same contract as InfluxReadingsStore."""

    def __init__(self, latest=None, rows=None, fail=False):
        self._latest = latest or {}
        self._rows = rows or []
        self.fail = fail
        self.calls = []

    def latest(self, station, since):
        self.calls.append(("latest", station, since))
        if self.fail:
            raise ReadingsUnavailable("connection refused")
        return {s: v for s, v in self._latest.items() if v.ts >= since}

    def history(self, station, start, stop, sensors, every, after, limit):
        self.calls.append(("history", station, start, stop, sensors, every, after, limit))
        if self.fail:
            raise ReadingsUnavailable("connection refused")
        rows = [r for r in self._rows if start <= r.ts < stop and (after is None or r.ts > after)]
        return [HistoryRow(r.ts, {s: r.values.get(s) for s in sensors}) for r in rows][:limit]

    def daily(self, spot, start, stop):
        self.calls.append(("daily", spot, start, stop))
        if self.fail:
            raise ReadingsUnavailable("connection refused")
        return []

    def close(self):
        pass


def value(sensor, v, minutes_ago=0, spot="dona-casilda", simulated=False):
    return LatestValue(sensor, v, NOW - timedelta(minutes=minutes_ago), spot, simulated)


FRESH = {
    "temperature": value("temperature", 18.0),
    "humidity": value("humidity", 60.0),
    "light": value("light", 20000.0, minutes_ago=1),
    "distance": value("distance", 150.0),
}


def rows_every_minute(count, start=NOW - timedelta(hours=1)):
    return [HistoryRow(start + timedelta(minutes=i), {"temperature": 10.0 + i, "light": 100.0 * i,
                                                      "humidity": 70.0, "distance": None})
            for i in range(count)]


def make_client(tmp_path, store):
    settings = Settings(_env_file=None, game_db_path=str(tmp_path / "game.db"), influxdb_url="",
                        mqtt_host="", station_id="station-01")
    app = create_app(settings, readings_store=store)
    app.state.clock = lambda: NOW
    return TestClient(app)


@pytest.fixture
def client_for(tmp_path):
    clients = []

    def build(store):
        client = make_client(tmp_path, store)
        client.__enter__()
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


# --- /api/readings/latest -------------------------------------------------------------------


def test_latest_returns_values_with_units_and_times(client_for):
    store = FakeStore(latest=FRESH)
    body = client_for(store).get("/api/readings/latest").json()
    assert body["station_id"] == "station-01"
    assert body["spot_id"] == "dona-casilda"
    assert body["simulated"] is False
    assert body["ts"] == "2026-11-17T10:00:00.000Z"
    assert body["readings"]["temperature"] == {"value": 18.0, "unit": "°C", "ts": "2026-11-17T10:00:00.000Z", "stale": False}
    assert body["readings"]["light"]["unit"] == "lux"
    assert store.calls[0] == ("latest", "station-01", NOW - timedelta(hours=24))


def test_latest_marks_stale_and_missing_sensors(client_for):
    store = FakeStore(latest={"temperature": value("temperature", 18.0, minutes_ago=30),
                              "light": value("light", 500.0, simulated=True)})
    body = client_for(store).get("/api/readings/latest").json()
    assert body["readings"]["temperature"]["stale"] is True
    assert body["readings"]["humidity"] is None
    assert body["simulated"] is True


def test_latest_without_data_is_404(client_for):
    response = client_for(FakeStore()).get("/api/readings/latest")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_other_station_can_be_requested(client_for):
    store = FakeStore(latest=FRESH)
    client_for(store).get("/api/readings/latest?station=simulator")
    assert store.calls[0][1] == "simulator"


@pytest.mark.parametrize("station", ["Station 1", "x\"y", "a--b", "-a"])
def test_invalid_station_is_422(client_for, station):
    response = client_for(FakeStore(latest=FRESH)).get("/api/readings/latest", params={"station": station})
    assert response.status_code == 422


# --- /api/readings (history) ------------------------------------------------------------------------


def test_history_defaults_to_the_last_24_hours_all_sensors(client_for):
    store = FakeStore(rows=rows_every_minute(3))
    body = client_for(store).get("/api/readings").json()
    assert body["from"] == "2026-11-16T10:00:00.000Z"
    assert body["to"] == "2026-11-17T10:00:00.000Z"
    assert body["units"] == {"temperature": "°C", "humidity": "% RH", "light": "lux", "distance": "cm"}
    assert [p["ts"] for p in body["points"]] == [
        "2026-11-17T09:00:00.000Z", "2026-11-17T09:01:00.000Z", "2026-11-17T09:02:00.000Z"]
    assert body["points"][0]["values"]["distance"] is None
    assert body["next"] is None


def test_history_filters_sensors_and_window(client_for):
    store = FakeStore(rows=rows_every_minute(3))
    body = client_for(store).get(
        "/api/readings?sensor=temperature&sensor=light&every=10m"
        "&from=2026-11-17T08:00:00Z&to=2026-11-17T10:00:00Z"
    ).json()
    assert body["units"] == {"temperature": "°C", "light": "lux"}
    assert set(body["points"][0]["values"]) == {"temperature", "light"}
    assert body["every"] == "10m"
    _, station, start, stop, sensors, every, after, limit = store.calls[0]
    assert sensors == ("temperature", "light") and every == "10m" and limit == 501


def test_history_paginates_with_next(client_for):
    client = client_for(FakeStore(rows=rows_every_minute(25)))
    first = client.get("/api/readings?limit=10&from=2026-11-17T08:00:00Z").json()
    assert len(first["points"]) == 10
    assert first["next"]
    seen = [p["ts"] for p in first["points"]]
    url = first["next"]
    while url:
        page = client.get(url).json()
        seen += [p["ts"] for p in page["points"]]
        url = page["next"]
    assert len(seen) == 25 == len(set(seen))  # every point once, none repeated
    assert seen == sorted(seen)
    query = parse_qs(urlparse(first["next"]).query)
    assert query["after"] == ["2026-11-17T09:09:00.000Z"]
    assert query["from"] == ["2026-11-17T08:00:00.000Z"]


def test_naive_times_are_utc(client_for):
    body = client_for(FakeStore()).get("/api/readings?from=2026-11-17T08:00:00&to=2026-11-17T09:00:00").json()
    assert (body["from"], body["to"]) == ("2026-11-17T08:00:00.000Z", "2026-11-17T09:00:00.000Z")


def test_times_with_offset_are_converted_to_utc(client_for):
    body = client_for(FakeStore()).get("/api/readings", params={
        "from": "2026-11-17T09:00:00+01:00", "to": "2026-11-17T10:00:00+01:00"}).json()
    assert body["from"] == "2026-11-17T08:00:00.000Z"


@pytest.mark.parametrize(
    "query",
    [
        "from=2026-11-17T10:00:00Z&to=2026-11-17T09:00:00Z",  # from after to
        "from=2026-09-01T00:00:00Z&to=2026-11-17T00:00:00Z",  # more than 31 days
        "limit=0",
        "limit=1001",
        "sensor=pressure",
        "every=7m",
        "from=yesterday",
    ],
)
def test_invalid_history_requests_are_422(client_for, query):
    response = client_for(FakeStore()).get(f"/api/readings?{query}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- /api/conditions ----------------------------------------------------------------------------------------


def test_conditions_good(client_for):
    body = client_for(FakeStore(latest=FRESH)).get("/api/conditions").json()
    assert body["level"] == "good"
    assert body["reasons"] == []
    assert body["ts"] == "2026-11-17T10:00:00.000Z"
    assert body["readings"]["temperature"]["value"] == 18.0


def test_conditions_poor_with_reasons(client_for):
    latest = {**FRESH, "light": value("light", 30.0)}
    body = client_for(FakeStore(latest=latest)).get("/api/conditions").json()
    assert body["level"] == "poor"
    assert body["reasons"][0]["code"] == "dark_poor"


def test_stale_values_are_not_used_for_conditions(client_for):
    latest = {**FRESH, "light": value("light", 30.0, minutes_ago=60)}  # dark, but an hour ago
    body = client_for(FakeStore(latest=latest)).get("/api/conditions").json()
    assert body["level"] == "good"
    assert body["missing"] == ["light"]


def test_conditions_without_data_is_unknown(client_for):
    body = client_for(FakeStore()).get("/api/conditions").json()
    assert body["level"] == "unknown"
    assert body["ts"] is None


# --- InfluxDB down -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/api/readings/latest", "/api/readings", "/api/conditions"])
def test_influxdb_down_is_503(client_for, path):
    response = client_for(FakeStore(fail=True)).get(path)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "readings_unavailable"


def test_game_endpoints_do_not_need_influxdb(client_for):
    assert client_for(FakeStore(fail=True)).get("/health").json()["checks"]["database"]["status"] == "ok"


# --- OpenAPI examples ------------------------------------------------------------------------------------------------


def test_openapi_has_the_endpoints_and_examples(client_for):
    spec = client_for(FakeStore()).get("/openapi.json").json()
    assert {"/api/readings/latest", "/api/readings", "/api/conditions"} <= set(spec["paths"])
    schemas = spec["components"]["schemas"]
    for name in ("LatestReadings", "History", "Conditions"):
        assert schemas[name]["examples"], name


# --- Flux queries ------------------------------------------------------------------------------------------------------


def test_latest_query_filters_station_and_picks_newest():
    flux = latest_query("sensor-data", "station-01", NOW)
    assert 'from(bucket: "sensor-data")' in flux
    assert 'range(start: time(v: "2026-11-17T10:00:00.000Z"))' in flux
    assert 'r.device == "station-01"' in flux
    assert "last()" in flux and "limit(n: 1)" in flux


def test_history_query_with_window_cursor_and_limit():
    flux = history_query("sensor-data", "station-01", NOW - timedelta(hours=1), NOW,
                         ("temperature",), "10m", NOW - timedelta(minutes=30), 501)
    assert 'r._field == "temperature"' in flux and "humidity" not in flux
    assert "aggregateWindow(every: 10m, fn: mean, createEmpty: false)" in flux
    assert 'r._time > time(v: "2026-11-17T09:30:00.000Z")' in flux
    assert "pivot(" in flux and "limit(n: 501)" in flux


def test_daily_query_filters_the_selected_spot_and_day():
    flux = daily_query("sensor-data", "dona-casilda", NOW - timedelta(days=1), NOW)
    assert 'r.location == "dona-casilda"' in flux
    assert 'range(start: time(v: "2026-11-16T10:00:00.000Z"), stop: time(v: "2026-11-17T10:00:00.000Z"))' in flux
    assert 'r._field == "temperature"' in flux and 'r._field == "distance"' in flux


def test_daily_query_rejects_unsafe_spot_id():
    with pytest.raises(ValueError):
        daily_query("sensor-data", 'x") |> drop()', NOW - timedelta(days=1), NOW)


@pytest.mark.parametrize(
    "station, sensors, every",
    [('x") |> drop() //', SENSORS, None), ("station-01", ("temperature", "bad"), None),
     ("station-01", SENSORS, "1y")],
)
def test_queries_reject_unsafe_values(station, sensors, every):
    with pytest.raises(ValueError):
        history_query("b", station, NOW - timedelta(hours=1), NOW, sensors, every, None, 10)
