"""Third-party data for the product (#37): forecast and air quality of a spot.

Two sources, both without an API key (docs/external-data.md has the spike):

- Open-Meteo: modelled temperature, humidity and UV index at a point.
- Open Data Euskadi: official air-quality index of the nearest station.

The rules of the integration, from the spike:

- **The backend calls them, never the browser**, so timeouts, caching and any
  future key live in one place.
- **Cached**: forecast 15 minutes, air quality 30 minutes, the list of stations a
  day. The station stays far below any rate limit.
- **Never in the way of the game.** A request waits at most ``wait_s`` seconds for
  a source. If the source is slow or down, the request gets the last good value
  (marked ``stale``) or nothing, and the fetch goes on in the background so the
  next request has it. After a failure the source is left alone for a minute.
  Nothing here raises: no internet means no external data, not an error.
- **Attribution and time** of every value travel with it (the API and the UI show them).

``enabled=False`` (``EXTERNAL_DATA=0``) turns it all off, and the tests inject a
``httpx.MockTransport``, so no test reaches the internet.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Generic, TypeVar

import httpx

log = logging.getLogger("api.external")

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://api.euskadi.eus/air-quality"
# Public services ask automated clients to say who they are. Nothing personal in it.
USER_AGENT = "nature-guess-iot-student-project/1.0"

FORECAST_TTL_S = 15 * 60          # Open-Meteo updates every 15 minutes
AIR_QUALITY_TTL_S = 30 * 60
STATIONS_TTL_S = 24 * 60 * 60     # the list of stations hardly ever changes
# A value that could not be refreshed is still shown, marked stale, for this long.
FORECAST_MAX_AGE_S = 3 * 60 * 60
AIR_QUALITY_MAX_AGE_S = 6 * 60 * 60
RETRY_AFTER_S = 60                # do not hammer a source that just failed

# The air-quality data arrive hours late (5 h on 10 Dec 2026), so a reading is
# still "the latest" for half a day. Older than that it says nothing about now.
AIR_QUALITY_MAX_OBSERVATION_AGE = timedelta(hours=12)
# A station further away than this does not tell the air of the spot.
AIR_QUALITY_MAX_DISTANCE_KM = 15.0
# The nearest station may be a mobile unit with no data: try the next ones.
AIR_QUALITY_CANDIDATES = 3
NO_INDEX = "Sin datos"            # an hour whose index is not published yet

T = TypeVar("T")


class NoDataError(RuntimeError):
    """The source answered, but it has nothing usable for this spot."""


@dataclass(frozen=True)
class Forecast:
    ts: datetime                  # UTC, time of the modelled values
    temperature: float | None     # °C
    humidity: float | None        # % relative humidity
    uv_index: float | None


@dataclass(frozen=True)
class AirQuality:
    ts: datetime                  # UTC, hour of the reading
    index: str                    # the official label, in Spanish ("Muy buena")
    station_id: str
    station_name: str
    distance_km: float


@dataclass(frozen=True)
class Cached(Generic[T]):
    value: T
    stale: bool                   # True when it could not be refreshed in time


# --- Parsing (pure functions, tested with the saved samples) -----------------------


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points (haversine formula)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def parse_forecast(data: dict) -> Forecast:
    """The ``current`` block of Open-Meteo, asked with ``timezone=GMT`` (so UTC)."""
    current = data["current"]
    ts = datetime.fromisoformat(current["time"]).replace(tzinfo=timezone.utc)
    forecast = Forecast(
        ts=ts,
        temperature=_number(current.get("temperature_2m")),
        humidity=_number(current.get("relative_humidity_2m")),
        uv_index=_number(current.get("uv_index")),
    )
    if forecast.temperature is None and forecast.humidity is None and forecast.uv_index is None:
        raise NoDataError("Open-Meteo returned no values")
    return forecast


def nearest_stations(stations: dict, lat: float, lon: float, limit: int, max_km: float) -> list[dict]:
    """The closest air-quality stations to the point, nearest first.

    Stations tagged "(meteo)" only measure weather: they have no air-quality index.
    """
    found = []
    for feature in stations["features"]:
        props = feature["properties"]
        if "(meteo)" in props["name"]:
            continue
        station_lon, station_lat = feature["geometry"]["coordinates"]
        km = distance_km(lat, lon, station_lat, station_lon)
        if km <= max_km:
            found.append({"id": str(props["id"]), "name": props["name"], "distance_km": round(km, 2)})
    return sorted(found, key=lambda s: s["distance_km"])[:limit]


def latest_air_quality(hours: list) -> tuple[datetime, str] | None:
    """The newest hour that has a real index: ``(time in UTC, label)``.

    The API pads the hours that have not happened yet with zeros and no index, and
    the data arrive late, so the last element is not the latest reading.
    """
    for hour in reversed(hours):
        station = hour["station"][0] if hour.get("station") else {}
        index = station.get("airQualityStation")
        if index and index != NO_INDEX:
            ts = datetime.fromisoformat(hour["date"].replace("Z", "+00:00"))
            return ts, index
    return None


def uv_level(uv_index: float) -> str:
    """The WHO scale: low (0-2), moderate (3-5), high (6-7), very high (8-10), extreme (11+)."""
    if uv_index < 3:
        return "low"
    if uv_index < 6:
        return "moderate"
    if uv_index < 8:
        return "high"
    if uv_index < 11:
        return "very_high"
    return "extreme"


# --- One source with its cache ------------------------------------------------------


@dataclass
class _Entry:
    value: Any = None
    fetched_at: float = 0.0
    failed_at: float | None = None


class _Source(Generic[T]):
    """A third-party source: cache, background refresh and a pause after a failure."""

    def __init__(self, name: str, fetch: Callable[..., T], *, ttl_s: float, max_age_s: float,
                 retry_after_s: float, wait_s: float, pool: ThreadPoolExecutor,
                 monotonic: Callable[[], float]):
        self.name, self._fetch = name, fetch
        self.ttl_s, self.max_age_s, self.retry_after_s, self.wait_s = ttl_s, max_age_s, retry_after_s, wait_s
        self._pool, self._monotonic = pool, monotonic
        self._lock = threading.Lock()
        self._entries: dict[tuple, _Entry] = {}
        self._pending: dict[tuple, Future] = {}

    def get(self, key: tuple, *, wait: bool = True) -> Cached[T] | None:
        """The value for ``key``: fresh, or stale, or None. Waits at most ``wait_s``."""
        future = self._refresh_if_needed(key)
        if future is not None and wait:
            try:
                future.result(timeout=self.wait_s)
            except FutureTimeout:
                log.info("%s is slow: answering without it, the fetch goes on", self.name)
        return self._usable(key)

    def _refresh_if_needed(self, key: tuple) -> Future | None:
        now = self._monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry.value is not None and now - entry.fetched_at < self.ttl_s:
                return None  # fresh
            if key in self._pending:
                return self._pending[key]
            if entry is not None and entry.failed_at is not None and now - entry.failed_at < self.retry_after_s:
                return None  # it failed a moment ago: do not try again yet
            try:
                future = self._pool.submit(self._refresh, key)
            except RuntimeError:  # the pool was closed: the API is shutting down
                return None
            self._pending[key] = future
            return future

    def _refresh(self, key: tuple) -> None:
        try:
            value = self._fetch(*key)
        except Exception as error:  # noqa: BLE001 - a third-party source must never break the API
            log.warning("%s unavailable: %s: %s", self.name, type(error).__name__, error)
            with self._lock:
                self._entries.setdefault(key, _Entry()).failed_at = self._monotonic()
        else:
            with self._lock:
                self._entries[key] = _Entry(value=value, fetched_at=self._monotonic())
        finally:
            with self._lock:
                self._pending.pop(key, None)

    def _usable(self, key: tuple) -> Cached[T] | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.value is None:
                return None
            age = self._monotonic() - entry.fetched_at
        if age > self.max_age_s:
            return None
        return Cached(entry.value, stale=age >= self.ttl_s)


# --- The client ------------------------------------------------------------------------


class ExternalData:
    """Forecast and air quality of a point. Every method answers fast and never raises."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        timeout_s: float = 5.0,
        wait_s: float = 4.0,
        client: httpx.Client | None = None,
        now: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        retry_after_s: float = RETRY_AFTER_S,
    ):
        self.enabled = enabled
        self._http = client or httpx.Client(
            timeout=httpx.Timeout(timeout_s, connect=min(2.0, timeout_s)),
            headers={"User-Agent": USER_AGENT},
        )
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._monotonic = monotonic
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="external-data")
        common = {"retry_after_s": retry_after_s, "wait_s": wait_s, "pool": self._pool, "monotonic": monotonic}
        self._forecast = _Source("Open-Meteo", self._fetch_forecast, ttl_s=FORECAST_TTL_S,
                                 max_age_s=FORECAST_MAX_AGE_S, **common)
        self._air = _Source("Open Data Euskadi", self._fetch_air_quality, ttl_s=AIR_QUALITY_TTL_S,
                            max_age_s=AIR_QUALITY_MAX_AGE_S, **common)
        self._stations_lock = threading.Lock()
        self._stations: tuple[float, dict] | None = None

    # -- Public ------------------------------------------------------------------

    def forecast(self, lat: float, lon: float) -> Cached[Forecast] | None:
        return self._forecast.get(_key(lat, lon)) if self.enabled else None

    def air_quality(self, lat: float, lon: float) -> Cached[AirQuality] | None:
        return self._air.get(_key(lat, lon)) if self.enabled else None

    def warm_up(self, lat: float, lon: float) -> None:
        """Start fetching both sources without waiting, so the first phone finds them cached."""
        if self.enabled:
            self._forecast.get(_key(lat, lon), wait=False)
            self._air.get(_key(lat, lon), wait=False)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._http.close()

    # -- Fetching (run in the pool's threads) ---------------------------------------

    def _get_json(self, url: str, params: dict | None = None) -> Any:
        response = self._http.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def _fetch_forecast(self, lat: float, lon: float) -> Forecast:
        data = self._get_json(OPEN_METEO_URL, {
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,uv_index",
            "timezone": "GMT",  # times in UTC: no zone conversion here
        })
        return parse_forecast(data)

    def _station_list(self) -> dict:
        with self._stations_lock:
            if self._stations is not None and self._monotonic() - self._stations[0] < STATIONS_TTL_S:
                return self._stations[1]
            stations = self._get_json(f"{AIR_QUALITY_URL}/stations", {"lang": "SPANISH"})
            self._stations = (self._monotonic(), stations)
            return stations

    def _fetch_air_quality(self, lat: float, lon: float) -> AirQuality:
        candidates = nearest_stations(self._station_list(), lat, lon, AIR_QUALITY_CANDIDATES,
                                      AIR_QUALITY_MAX_DISTANCE_KM)
        if not candidates:
            raise NoDataError(f"no air-quality station within {AIR_QUALITY_MAX_DISTANCE_KM:g} km")
        now = self._now()
        today, yesterday = now.date(), now.date() - timedelta(days=1)
        for station in candidates:
            hours = self._get_json(
                f"{AIR_QUALITY_URL}/measurements/hourly/stations/{station['id']}/from/{yesterday}/to/{today}",
                {"lang": "SPANISH"},
            )
            latest = latest_air_quality(hours)
            if latest and now - latest[0] <= AIR_QUALITY_MAX_OBSERVATION_AGE:
                return AirQuality(ts=latest[0], index=latest[1], station_id=station["id"],
                                  station_name=station["name"].title(), distance_km=station["distance_km"])
        raise NoDataError("the nearest stations have no recent air-quality index")


def _key(lat: float, lon: float) -> tuple[float, float]:
    """About 100 m: two spots of the same park share one fetch."""
    return round(lat, 3), round(lon, 3)
