"""Play spots for the map (#34).

    GET /api/spots   -> every spot with its position, the walk conditions measured
                        there and the best score ever played there

The conditions come from the station readings tagged with each spot
(``location`` in InfluxDB), so a spot shows live data only while a station is
(or recently was) installed there. Every other spot is ``unknown``: the map says
so instead of guessing. External data for the other parks would belong to #37.

Only SQLite is needed for the spots and the scores. If InfluxDB is down the
endpoint still answers, with ``readings_available: false`` and every spot
``unknown``, so the map and the list do not disappear with the telemetry.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.readings_store import LatestValue, ReadingsUnavailable
from conditions import classify
from storage import to_iso

router = APIRouter(tags=["spots"])
log = logging.getLogger("api.spots")

TS_EXAMPLE = "2026-12-01T10:03:02.000Z"


class SpotConditions(BaseModel):
    level: Literal["good", "fair", "poor", "unknown"] = Field(
        description="Walk verdict from the readings of this spot (docs/conditions.md); "
                    "`unknown` when it has no recent reading"
    )
    ts: str | None = Field(description="Time of the newest reading of this spot, or null if it has none")
    simulated: bool = Field(description="True when the verdict is based on simulated sensor values")


class BestScore(BaseModel):
    nickname: str
    total: int
    difficulty: str


class SpotOut(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    current: bool = Field(description="True for the spot where the station is installed now (SPOT_ID)")
    conditions: SpotConditions
    best_score: BestScore | None = Field(description="Best finished game played here, or null if there is none")


class SpotList(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "readings_available": True,
        "spots": [{
            "id": "dona-casilda", "name": "Parque de Doña Casilda de Iturrizar",
            "lat": 43.2657937, "lon": -2.941587, "current": True,
            "conditions": {"level": "good", "ts": TS_EXAMPLE, "simulated": False},
            "best_score": {"nickname": "Miren", "total": 498, "difficulty": "normal"},
        }, {
            "id": "europa", "name": "Parque Europa", "lat": 43.2538482, "lon": -2.9047895,
            "current": False,
            "conditions": {"level": "unknown", "ts": None, "simulated": False},
            "best_score": None,
        }],
    }]})

    readings_available: bool = Field(description="False when InfluxDB could not be queried")
    spots: list[SpotOut]


def spot_conditions(values: dict[str, LatestValue], now: datetime, stale_after: timedelta) -> SpotConditions:
    """The verdict of one spot from its latest values, ignoring the stale ones.

    Same rule as ``/api/conditions``: a value older than ``stale_after`` is not
    used, and a spot left with nothing to judge is ``unknown``.
    """
    fresh = {sensor: v for sensor, v in values.items() if now - v.ts <= stale_after}
    verdict = classify({sensor: v.value for sensor, v in fresh.items()})
    newest = max((v.ts for v in values.values()), default=None)
    return SpotConditions(
        level=verdict.level.value,
        ts=to_iso(newest) if newest else None,
        simulated=any(v.simulated for v in fresh.values()),
    )


@router.get("/spots", response_model=SpotList, summary="Play spots with conditions and best score")
def list_spots(request: Request) -> SpotList:
    """Every spot, ordered by name. The map shows the verdict as a word and an
    icon, never only as a colour."""
    settings = request.app.state.settings
    repo = request.app.state.repo
    # Overridable in tests through app.state.clock, like the readings endpoints.
    now = getattr(request.app.state, "clock", lambda: datetime.now(timezone.utc))()

    try:
        by_spot = request.app.state.readings.latest_by_spot(
            now - timedelta(hours=settings.readings_latest_window_h)
        )
        readings_available = True
    except ReadingsUnavailable:
        log.warning("InfluxDB is unavailable: the spots are listed without conditions")
        by_spot, readings_available = {}, False

    stale_after = timedelta(seconds=settings.readings_stale_after_s)
    spots = []
    for spot in repo.list_spots():
        best = repo.leaderboard(spot_id=spot.id, limit=1)
        spots.append(SpotOut(
            id=spot.id,
            name=spot.name,
            lat=spot.lat,
            lon=spot.lon,
            current=spot.id == settings.spot_id,
            conditions=spot_conditions(by_spot.get(spot.id, {}), now, stale_after),
            best_score=BestScore(nickname=best[0].nickname, total=best[0].total,
                                 difficulty=best[0].difficulty) if best else None,
        ))
    return SpotList(readings_available=readings_available, spots=spots)
