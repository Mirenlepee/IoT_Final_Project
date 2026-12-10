"""Official forecast and air quality of a spot (#37).

    GET /api/external?spot=dona-casilda

The data come from third-party services (docs/external-data.md) through
``app.external_data``, which caches them and never lets a slow or missing
service break the answer: this endpoint always returns 200, with ``null`` for
what is not available (no internet, a source down, nothing recent). The UI hides
a block that is ``null``. The game never depends on it.

The station's own verdict (``/api/conditions``, the map, the LED) is computed from
its sensors only, so that everything on the Pi says the same. External data are
shown next to it, not mixed into it.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.errors import ErrorResponse
from app.external_data import AirQuality, Cached, Forecast, uv_level
from app.readings_store import SLUG, ReadingsUnavailable
from conditions import AIR_QUALITY_LEVELS
from storage import to_iso

router = APIRouter(tags=["external"])
log = logging.getLogger("api.external")

TS_EXAMPLE = "2026-12-10T11:30:00.000Z"


class SpotRef(BaseModel):
    id: str
    name: str


class ForecastOut(BaseModel):
    source: str = Field(description="Name of the service")
    attribution: str = Field(description="Text the licence asks to show next to the data")
    ts: str = Field(description="UTC time of the modelled values. It is a forecast model, not a measurement")
    stale: bool = Field(description="True when the service could not be asked again and this is an older answer")
    temperature: float | None = Field(description="°C")
    humidity: float | None = Field(description="% relative humidity")
    uv_index: float | None
    uv_level: Literal["low", "moderate", "high", "very_high", "extreme"] | None = Field(
        description="WHO scale of `uv_index`"
    )


class AirStation(BaseModel):
    id: str
    name: str
    distance_km: float = Field(description="From the spot to the official station")


class AirQualityOut(BaseModel):
    source: str
    attribution: str
    ts: str = Field(description="UTC hour of the reading. These data arrive hours late")
    stale: bool
    index: str = Field(description="The official label, in Spanish (Muy buena, Buena, Regular, Malo…)")
    level: Literal["good", "fair", "poor", "unknown"] = Field(
        description="`index` as the walk-conditions scale (docs/conditions.md); `unknown` for a label not seen before"
    )
    station: AirStation


class ValueComparison(BaseModel):
    station: float = Field(description="What the station's sensor says")
    forecast: float = Field(description="What the forecast model says")
    difference: float = Field(description="`station` minus `forecast`")
    unit: str


class Comparison(BaseModel):
    temperature: ValueComparison | None
    humidity: ValueComparison | None


class ExternalOut(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "spot": {"id": "dona-casilda", "name": "Parque de Doña Casilda de Iturrizar"},
        "forecast": {
            "source": "Open-Meteo", "attribution": "Weather data by Open-Meteo.com", "ts": TS_EXAMPLE,
            "stale": False, "temperature": 13.4, "humidity": 70.0, "uv_index": 1.25, "uv_level": "low",
        },
        "air_quality": {
            "source": "Open Data Euskadi", "attribution": "Air quality: Open Data Euskadi",
            "ts": "2026-12-10T06:00:00.000Z", "stale": False, "index": "Muy buena", "level": "good",
            "station": {"id": "60", "name": "Mazarredo", "distance_km": 0.56},
        },
        "comparison": {
            "temperature": {"station": 14.1, "forecast": 13.4, "difference": 0.7, "unit": "°C"},
            "humidity": {"station": 68.0, "forecast": 70.0, "difference": -2.0, "unit": "%"},
        },
    }]})

    spot: SpotRef
    forecast: ForecastOut | None = Field(description="Null when Open-Meteo cannot be reached or has no recent values")
    air_quality: AirQualityOut | None = Field(
        description="Null when the official service cannot be reached or no station near the spot has a recent index"
    )
    comparison: Comparison | None = Field(
        description="Station against forecast. Only for the spot where the station is, and only with fresh real "
                    "readings and a fresh forecast; otherwise null"
    )


def _forecast_out(cached: Cached[Forecast]) -> ForecastOut:
    forecast = cached.value
    return ForecastOut(
        source="Open-Meteo", attribution="Weather data by Open-Meteo.com",
        ts=to_iso(forecast.ts), stale=cached.stale,
        temperature=forecast.temperature, humidity=forecast.humidity, uv_index=forecast.uv_index,
        uv_level=uv_level(forecast.uv_index) if forecast.uv_index is not None else None,
    )


def _air_quality_out(cached: Cached[AirQuality]) -> AirQualityOut:
    air = cached.value
    level = AIR_QUALITY_LEVELS.get(air.index.strip().lower())
    return AirQualityOut(
        source="Open Data Euskadi", attribution="Air quality: Open Data Euskadi",
        ts=to_iso(air.ts), stale=cached.stale, index=air.index,
        level=level.value if level else "unknown",
        station=AirStation(id=air.station_id, name=air.station_name, distance_km=air.distance_km),
    )


def _comparison(request: Request, spot_id: str, forecast: Cached[Forecast] | None) -> Comparison | None:
    """Our sensors against the model. Only where the station is, and only when both are real and fresh."""
    settings = request.app.state.settings
    if forecast is None or forecast.stale or spot_id != settings.spot_id:
        return None
    now = getattr(request.app.state, "clock", lambda: datetime.now(timezone.utc))()
    try:
        values = request.app.state.readings.latest(
            settings.station_id, now - timedelta(hours=settings.readings_latest_window_h))
    except ReadingsUnavailable:
        return None
    stale_after = timedelta(seconds=settings.readings_stale_after_s)

    def compare(sensor: str, modelled: float | None, unit: str) -> ValueComparison | None:
        measured = values.get(sensor)
        if modelled is None or measured is None or measured.simulated or now - measured.ts > stale_after:
            return None
        return ValueComparison(station=measured.value, forecast=modelled,
                               difference=round(measured.value - modelled, 1), unit=unit)

    comparison = Comparison(temperature=compare("temperature", forecast.value.temperature, "°C"),
                            humidity=compare("humidity", forecast.value.humidity, "%"))
    return comparison if comparison.temperature or comparison.humidity else None


@router.get(
    "/external", response_model=ExternalOut, summary="Official forecast and air quality of a spot",
    responses={404: {"model": ErrorResponse, "description": "`not_found`: there is no spot with that id"}},
)
def external(
    request: Request,
    spot: Annotated[str | None, Query(
        pattern=SLUG.pattern,
        description="Id of the spot (see `GET /api/spots`). Default: the spot where the station is (SPOT_ID)",
    )] = None,
) -> ExternalOut:
    """What third-party services say about the spot: the Open-Meteo forecast (temperature,
    humidity, UV index) and the air-quality index of the nearest official station, each with its
    source, time and attribution, and for the station's own spot the comparison with its sensors.

    Always answers 200: a source that is down, slow or without recent data is `null`. Values are
    cached (forecast 15 min, air quality 30 min), so the services are called only now and then."""
    spot_id = spot or request.app.state.settings.spot_id
    found = request.app.state.repo.get_spot(spot_id)  # NotFoundError -> 404
    external_data = request.app.state.external
    forecast = external_data.forecast(found.lat, found.lon)
    air = external_data.air_quality(found.lat, found.lon)
    return ExternalOut(
        spot=SpotRef(id=found.id, name=found.name),
        forecast=_forecast_out(forecast) if forecast else None,
        air_quality=_air_quality_out(air) if air else None,
        comparison=_comparison(request, found.id, forecast),
    )
