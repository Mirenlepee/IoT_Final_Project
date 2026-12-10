"""Tests of the third-party data client (#37): parsing, cache, offline and slow sources.

No test reaches the internet: the client gets an ``httpx.MockTransport``.
"""

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from app.external_data import (
    AIR_QUALITY_MAX_AGE_S,
    AIR_QUALITY_TTL_S,
    FORECAST_MAX_AGE_S,
    FORECAST_TTL_S,
    RETRY_AFTER_S,
    ExternalData,
    NoDataError,
    distance_km,
    latest_air_quality,
    nearest_stations,
    parse_forecast,
    uv_level,
)

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "samples" / "external-data"
NOW = datetime(2026, 12, 10, 11, 40, tzinfo=timezone.utc)
LAT, LON = 43.2658, -2.9416  # Doña Casilda park

FORECAST_BODY = {"current": {"time": "2026-12-10T11:30", "temperature_2m": 13.4,
                             "relative_humidity_2m": 70, "uv_index": 1.25}}
STATIONS_BODY = {"type": "FeatureCollection", "features": [
    {"geometry": {"coordinates": [-2.9338, 43.2640]}, "properties": {"id": "60", "name": "MAZARREDO"}},
    {"geometry": {"coordinates": [-2.9345, 43.2630]}, "properties": {"id": "87", "name": "BANDERAS (meteo)"}},
    {"geometry": {"coordinates": [-2.9040, 43.2530]}, "properties": {"id": "62", "name": "EUROPA"}},
    {"geometry": {"coordinates": [-3.5000, 42.5000]}, "properties": {"id": "99", "name": "FAR AWAY"}},
]}


def hourly(*hours):
    """Hourly readings like the API's: (UTC time, index or None for a padded hour)."""
    return [{"date": ts, "station": [{"id": "60", "name": "MAZARREDO",
                                      **({"airQualityStation": index} if index else {}),
                                      "measurements": []}]} for ts, index in hours]


GOOD_HOURS = hourly(("2026-12-10T06:00:00Z", "Muy buena"), ("2026-12-10T07:00:00Z", "Buena"),
                    ("2026-12-10T08:00:00Z", None), ("2026-12-10T23:00:00Z", None))


class Server:
    """A fake of both services that counts the calls and can fail or stall."""

    def __init__(self):
        self.calls = []
        self.fail = None            # an exception to raise, or an HTTP status to answer
        self.hours = {"60": GOOD_HOURS, "62": GOOD_HOURS}
        self.gate = None            # a threading.Event the forecast waits for

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        if isinstance(self.fail, Exception):
            raise self.fail
        if isinstance(self.fail, int):
            return httpx.Response(self.fail)
        if "open-meteo" in url:
            if self.gate:
                self.gate.wait(5)
            return httpx.Response(200, json=FORECAST_BODY)
        if url.split("?")[0].endswith("/stations"):
            return httpx.Response(200, json=STATIONS_BODY)
        station = url.split("/stations/")[1].split("/")[0]
        return httpx.Response(200, json=self.hours.get(station, []))

    def count(self, part):
        return sum(part in call for call in self.calls)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


@pytest.fixture
def server():
    return Server()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make(server, clock):
    built = []

    def factory(**options):
        options.setdefault("wait_s", 2.0)
        client = ExternalData(client=httpx.Client(transport=httpx.MockTransport(server)),
                              now=lambda: NOW, monotonic=clock, **options)
        built.append(client)
        return client

    yield factory
    for client in built:
        client.close()


# --- Parsing -----------------------------------------------------------------------------------


def test_parse_forecast_of_the_saved_sample():
    forecast = parse_forecast(json.loads((SAMPLES / "open-meteo-current.json").read_text(encoding="utf-8")))
    assert (forecast.temperature, forecast.humidity, forecast.uv_index) == (16.3, 85.0, 0.05)
    assert forecast.ts == datetime(2026, 11, 12, 15, 30, tzinfo=timezone.utc)


def test_parse_forecast_keeps_missing_values_as_none():
    forecast = parse_forecast({"current": {"time": "2026-12-10T11:30", "temperature_2m": 9.0, "uv_index": None}})
    assert (forecast.temperature, forecast.humidity, forecast.uv_index) == (9.0, None, None)


def test_parse_forecast_with_nothing_is_no_data():
    with pytest.raises(NoDataError):
        parse_forecast({"current": {"time": "2026-12-10T11:30"}})


def test_latest_air_quality_skips_the_padded_hours_of_the_saved_sample():
    hours = json.loads((SAMPLES / "air-quality-hourly.json").read_text(encoding="utf-8"))
    ts, index = latest_air_quality(hours)
    assert index == "Muy buena" and ts == datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)


def test_latest_air_quality_ignores_no_data_and_returns_none_without_an_index():
    assert latest_air_quality(hourly(("2026-12-10T06:00:00Z", "Sin datos"), ("2026-12-10T07:00:00Z", None))) is None
    assert latest_air_quality([]) is None
    # the newest real hour, not the newest element
    assert latest_air_quality(GOOD_HOURS)[1] == "Buena"


def test_nearest_stations_skip_weather_only_ones_and_far_ones_and_sort_by_distance():
    found = nearest_stations(STATIONS_BODY, LAT, LON, limit=3, max_km=15)
    assert [s["id"] for s in found] == ["60", "62"]  # 87 is "(meteo)", 99 is far away
    assert found[0]["distance_km"] < found[1]["distance_km"]
    assert nearest_stations(STATIONS_BODY, LAT, LON, limit=1, max_km=15)[0]["id"] == "60"


def test_distance_is_about_right():
    assert distance_km(43.2658, -2.9416, 43.2658, -2.9416) == 0
    assert 2.0 < distance_km(43.2658, -2.9416, 43.2538, -2.9048) < 3.5  # Doña Casilda to Parque Europa


@pytest.mark.parametrize("uv, level", [(0, "low"), (2.9, "low"), (3, "moderate"), (5.9, "moderate"),
                                       (6, "high"), (7.9, "high"), (8, "very_high"), (10.9, "very_high"),
                                       (11, "extreme")])
def test_uv_level_follows_the_who_scale(uv, level):
    assert uv_level(uv) == level


# --- The client: fetch and cache ----------------------------------------------------------------


def test_forecast_is_fetched_and_cached(make, server, clock):
    external = make()
    first = external.forecast(LAT, LON)
    assert first.value.temperature == 13.4 and first.stale is False
    external.forecast(LAT, LON)
    assert server.count("open-meteo") == 1
    # the request carries what the spike decided: the point, the three values, UTC
    sent = server.calls[0]
    assert "latitude=43.266" in sent and "uv_index" in sent and "timezone=GMT" in sent
    clock.advance(FORECAST_TTL_S + 1)
    external.forecast(LAT, LON)
    assert server.count("open-meteo") == 2


def test_air_quality_uses_the_nearest_station_and_caches_the_list_of_stations(make, server, clock):
    external = make()
    air = external.air_quality(LAT, LON).value
    assert (air.station_id, air.station_name, air.index) == ("60", "Mazarredo", "Buena")
    assert air.ts == datetime(2026, 12, 10, 7, 0, tzinfo=timezone.utc)
    assert 0 < air.distance_km < 1
    clock.advance(AIR_QUALITY_TTL_S + 1)
    external.air_quality(LAT, LON)
    assert server.count("/stations?") == 1  # the list is cached for a day
    assert server.count("/hourly/stations/60/") == 2
    assert "from/2026-12-09/to/2026-12-10" in server.calls[-1]


def test_two_spots_of_the_same_park_share_one_fetch(make, server):
    external = make()
    external.forecast(43.26581, -2.94161)
    external.forecast(43.26584, -2.94158)
    assert server.count("open-meteo") == 1


def test_air_quality_tries_the_next_station_when_the_nearest_has_no_data(make, server):
    server.hours["60"] = hourly(("2026-12-10T06:00:00Z", "Sin datos"))
    air = make().air_quality(LAT, LON).value
    assert (air.station_id, air.station_name) == ("62", "Europa")


def test_air_quality_older_than_half_a_day_is_not_shown(make, server):
    server.hours = {"60": hourly(("2026-12-09T20:00:00Z", "Buena")), "62": []}  # 15 h old
    assert make().air_quality(LAT, LON) is None


def test_air_quality_without_a_station_near_the_spot_is_none(make):
    assert make().air_quality(36.7, -4.4) is None  # Málaga


def test_disabled_never_calls_anything(make, server):
    external = make(enabled=False)
    assert external.forecast(LAT, LON) is None and external.air_quality(LAT, LON) is None
    external.warm_up(LAT, LON)
    assert server.calls == []


# --- The client: offline, errors and slow sources ------------------------------------------------


@pytest.mark.parametrize("failure", [httpx.ConnectError("no network"), httpx.ReadTimeout("slow"), 500, 429])
def test_a_failing_source_is_none_and_is_left_alone_for_a_minute(make, server, clock, failure):
    server.fail = failure
    external = make()
    assert external.forecast(LAT, LON) is None
    assert external.forecast(LAT, LON) is None
    assert server.count("open-meteo") == 1  # the second request did not call again
    server.fail = None
    clock.advance(RETRY_AFTER_S + 1)
    assert external.forecast(LAT, LON).value.temperature == 13.4  # it came back by itself


def test_a_body_that_is_not_what_we_expect_is_none_and_not_an_error():
    html = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>a proxy login page</html>"))
    external = ExternalData(client=httpx.Client(transport=html), now=lambda: NOW, wait_s=2.0)
    try:
        assert external.forecast(LAT, LON) is None
        assert external.air_quality(LAT, LON) is None
    finally:
        external.close()


def test_when_it_cannot_refresh_it_serves_the_last_value_as_stale_and_then_gives_up(make, server, clock):
    external = make()
    assert external.forecast(LAT, LON).stale is False
    server.fail = httpx.ConnectError("the Pi lost its internet")
    clock.advance(FORECAST_TTL_S + 1)
    old = external.forecast(LAT, LON)
    assert old.value.temperature == 13.4 and old.stale is True
    clock.advance(FORECAST_MAX_AGE_S)
    assert external.forecast(LAT, LON) is None  # too old to say anything about now


def test_air_quality_stale_window_is_longer_than_the_forecast_one():
    assert AIR_QUALITY_MAX_AGE_S > FORECAST_MAX_AGE_S


def test_a_slow_source_does_not_hold_the_request_and_fills_the_cache_for_the_next_one(make, server):
    server.gate = threading.Event()
    external = make(wait_s=0.1)
    started = time.monotonic()
    assert external.forecast(LAT, LON) is None
    assert time.monotonic() - started < 1.5  # it answered without the source
    server.gate.set()
    deadline = time.monotonic() + 3
    result = None
    while result is None and time.monotonic() < deadline:
        time.sleep(0.02)
        result = external.forecast(LAT, LON)
    assert result is not None and result.value.temperature == 13.4
    assert server.count("open-meteo") == 1  # one fetch served both requests


def test_warm_up_fetches_in_the_background(make, server):
    external = make()
    external.warm_up(LAT, LON)
    deadline = time.monotonic() + 3
    while server.count("open-meteo") == 0 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert server.count("open-meteo") == 1
    # a second warm-up while it is fresh does nothing
    time.sleep(0.1)
    external.warm_up(LAT, LON)
    assert server.count("open-meteo") == 1
