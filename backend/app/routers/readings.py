"""Readings endpoints (#26): latest values, history and walk conditions.

All times are UTC ISO 8601 (``2026-11-17T09:15:00.000Z``); every value carries
its unit. Data come from InfluxDB through ``app.state.readings``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.errors import READINGS_UNAVAILABLE, ErrorResponse
from app.readings_store import SENSORS, UNITS, WINDOWS, LatestValue
from conditions import classify
from storage import to_iso

router = APIRouter(prefix="/readings", tags=["readings"])
conditions_router = APIRouter(tags=["readings"])

Sensor = Literal["temperature", "humidity", "light", "distance"]
MAX_RANGE = timedelta(days=31)
MAX_LIMIT = 1000
STATION_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"

TS_EXAMPLE = "2026-11-17T09:15:00.000Z"
STATION_DESCRIPTION = "Station id (tag `device` in InfluxDB). Default: the API's STATION_ID"


# --- Response models (with OpenAPI examples) ------------------------------------------------


class SensorValue(BaseModel):
    value: float
    unit: str
    ts: str = Field(description="UTC time of this value")
    stale: bool = Field(description="True when the value is older than READINGS_STALE_AFTER_S")


class LatestReadings(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "station_id": "station-01",
        "spot_id": "dona-casilda",
        "simulated": False,
        "ts": TS_EXAMPLE,
        "readings": {
            "temperature": {"value": 14.6, "unit": "°C", "ts": TS_EXAMPLE, "stale": False},
            "humidity": {"value": 81.0, "unit": "% RH", "ts": TS_EXAMPLE, "stale": False},
            "light": {"value": 5230.0, "unit": "lux", "ts": TS_EXAMPLE, "stale": False},
            "distance": None,
        },
    }]})

    station_id: str
    spot_id: str | None = Field(description="Spot of the newest value")
    simulated: bool = Field(description="True if any value comes from the simulated mode")
    ts: str = Field(description="Time of the newest value")
    readings: dict[str, SensorValue | None] = Field(
        description="One entry per sensor; null when it has no value in the window"
    )


class HistoryPoint(BaseModel):
    ts: str
    values: dict[str, float | None]


class History(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "station_id": "station-01",
        "from": "2026-11-17T08:00:00.000Z",
        "to": "2026-11-17T09:00:00.000Z",
        "every": "10m",
        "units": {"temperature": "°C", "light": "lux"},
        "points": [
            {"ts": "2026-11-17T08:10:00.000Z", "values": {"temperature": 13.9, "light": 3120.5}},
            {"ts": "2026-11-17T08:20:00.000Z", "values": {"temperature": 14.2, "light": 4210.0}},
        ],
        "next": None,
    }]})

    station_id: str
    from_: str = Field(alias="from")
    to: str
    every: str | None = Field(description="Aggregation window (mean), or null for raw points")
    units: dict[str, str]
    points: list[HistoryPoint]
    next: str | None = Field(description="URL of the next page, or null on the last page")


class ConditionReason(BaseModel):
    factor: str
    level: str
    code: str
    message: str
    value: float | str


class Conditions(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "level": "fair",
        "reasons": [{"factor": "temperature", "level": "fair", "code": "cold_fair",
                     "message": "It is cold", "value": 9.5}],
        "missing": ["distance"],
        "ts": TS_EXAMPLE,
        "readings": {"temperature": {"value": 9.5, "unit": "°C", "ts": TS_EXAMPLE, "stale": False}},
    }]})

    level: Literal["good", "fair", "poor", "unknown"]
    reasons: list[ConditionReason]
    missing: list[str] = Field(description="Factors without fresh data, ignored by the verdict")
    ts: str | None = Field(description="Time of the newest reading used")
    readings: dict[str, SensorValue | None]


# --- Helpers -------------------------------------------------------------------------------------


def _station(request: Request, station: str | None) -> str:
    return station or request.app.state.settings.station_id


def _utc(moment: datetime) -> datetime:
    """Query times without a zone are taken as UTC."""
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def _now(request: Request) -> datetime:
    # Overridable in tests through app.state.clock.
    return getattr(request.app.state, "clock", lambda: datetime.now(timezone.utc))()


def _latest(request: Request, station: str) -> tuple[dict[str, LatestValue], dict[str, SensorValue | None]]:
    settings = request.app.state.settings
    now = _now(request)
    values = request.app.state.readings.latest(station, now - timedelta(hours=settings.readings_latest_window_h))
    stale_after = timedelta(seconds=settings.readings_stale_after_s)
    readings: dict[str, SensorValue | None] = {
        sensor: SensorValue(value=v.value, unit=UNITS[sensor], ts=to_iso(v.ts), stale=now - v.ts > stale_after)
        if (v := values.get(sensor)) else None
        for sensor in SENSORS
    }
    return values, readings


# --- Endpoints ------------------------------------------------------------------------------------------


@router.get("/latest", response_model=LatestReadings, summary="Latest value of each sensor",
            responses={404: {"model": ErrorResponse,
                             "description": "`not_found`: the station sent nothing in the last READINGS_LATEST_WINDOW_H hours"},
                       **READINGS_UNAVAILABLE})
def latest(
    request: Request,
    station: Annotated[str | None, Query(pattern=STATION_PATTERN, description=STATION_DESCRIPTION)] = None,
) -> LatestReadings:
    """The newest value of each sensor within the last READINGS_LATEST_WINDOW_H hours.
    404 `not_found` when the station sent nothing in that window; 503
    `readings_unavailable` when InfluxDB is down."""
    station = _station(request, station)
    values, readings = _latest(request, station)
    if not values:
        raise HTTPException(404, f"no readings from {station} in the last "
                                 f"{request.app.state.settings.readings_latest_window_h} h")
    newest = max(values.values(), key=lambda v: v.ts)
    return LatestReadings(
        station_id=station,
        spot_id=newest.spot_id,
        simulated=any(v.simulated for v in values.values()),
        ts=to_iso(newest.ts),
        readings=readings,
    )


@router.get("", response_model=History, response_model_by_alias=True, summary="History of the readings",
            responses={422: {"model": ErrorResponse,
                             "description": "`validation_error`: `from` is not before `to`, the range is longer "
                                            "than 31 days, or a parameter is not valid"},
                       **READINGS_UNAVAILABLE})
def history(
    request: Request,
    from_: Annotated[datetime | None, Query(alias="from", description="Start (inclusive), ISO 8601. Default: 24 h before `to`")] = None,
    to: Annotated[datetime | None, Query(description="End (exclusive), ISO 8601. Default: now")] = None,
    sensor: Annotated[list[Sensor] | None, Query(description="Sensors to include (repeatable). Default: all")] = None,
    every: Annotated[Literal[WINDOWS] | None, Query(description="Average over windows of this size")] = None,  # type: ignore[valid-type]
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Points per page")] = 500,
    after: Annotated[datetime | None, Query(description="Cursor: only points after this time (use `next`)")] = None,
    station: Annotated[str | None, Query(pattern=STATION_PATTERN, description=STATION_DESCRIPTION)] = None,
) -> History:
    """Points in `[from, to)`, oldest first. Times without a zone are UTC.
    The range is at most 31 days; pages hold at most 1000 points and `next`
    gives the URL of the following page."""
    station = _station(request, station)
    stop = _utc(to) if to else _now(request)
    start = _utc(from_) if from_ else stop - timedelta(hours=24)
    if start >= stop:
        raise HTTPException(422, "`from` must be before `to`")
    if stop - start > MAX_RANGE:
        raise HTTPException(422, "the range can be at most 31 days; use a smaller range or pages")
    sensors = tuple(dict.fromkeys(sensor)) if sensor else SENSORS

    rows = request.app.state.readings.history(
        station, start, stop, sensors, every, _utc(after) if after else None, limit + 1
    )
    page, more = rows[:limit], len(rows) > limit
    next_url = None
    if more:
        next_url = str(request.url.include_query_params(
            after=to_iso(page[-1].ts), **{"from": to_iso(start), "to": to_iso(stop)}
        ))
    return History(
        station_id=station,
        **{"from": to_iso(start)},
        to=to_iso(stop),
        every=every,
        units={s: UNITS[s] for s in sensors},
        points=[HistoryPoint(ts=to_iso(r.ts), values=r.values) for r in page],
        next=next_url,
    )


@conditions_router.get("/conditions", response_model=Conditions, summary="Walk conditions now",
                       responses=READINGS_UNAVAILABLE)
def conditions(
    request: Request,
    station: Annotated[str | None, Query(pattern=STATION_PATTERN, description=STATION_DESCRIPTION)] = None,
) -> Conditions:
    """Good / fair / poor verdict for a walk (docs/conditions.md) from the latest
    readings. Stale values are not used: they are listed in `missing`."""
    station = _station(request, station)
    values, readings = _latest(request, station)
    fresh = {s: (r.value if r and not r.stale else None) for s, r in readings.items()}
    # Only the station's sensors, on purpose (decided in #37, docs/conditions.md): the verdict on
    # the phone, on the map and on the LED must be the same. The official air quality and UV are
    # shown next to it by GET /api/external. classify() accepts air_quality= and uv_index=.
    verdict = classify(fresh).to_dict()
    newest = max((v.ts for v in values.values()), default=None)
    return Conditions(**verdict, ts=to_iso(newest) if newest else None, readings=readings)
