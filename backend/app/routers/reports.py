"""Daily sensor and game analytics."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.analytics import most_misjudged_quantities, summarize_readings
from app.errors import READINGS_UNAVAILABLE
from app.readings_store import SLUG
from game import Question
from storage import to_iso

router = APIRouter(prefix="/reports", tags=["reports"])


class GameMisjudgement(BaseModel):
    quantity: str
    mean_misjudgement: float
    count: int


class DailyReport(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "spot": "dona-casilda",
        "day": "2026-12-01",
        "readings": {
            "temperature": {"count": 5760, "mean": 12.4, "median": 12.1, "min": 8.2, "max": 17.9,
                            "trend_per_hour": 0.35},
            "humidity": {"count": 5760, "mean": 78.3, "median": 79.0, "min": 55.0, "max": 93.5,
                         "trend_per_hour": None},
        },
        "game": [{"quantity": "light", "mean_misjudgement": 41.5, "count": 12}],
    }]})

    spot: str
    day: date = Field(description="The UTC day summarised")
    readings: dict[str, dict[str, float | int | None]] = Field(
        description="Per sensor: `count`, `mean`, `median`, `min`, `max` and `trend_per_hour`. "
                    "A sensor with no readings that day is left out. `trend_per_hour` is null "
                    "while the readings cover less than 30 minutes"
    )
    game: list[GameMisjudgement] = Field(
        description="Quantities of the day's rounds, the most misjudged first. Void rounds do not count"
    )


@router.get("/daily", response_model=DailyReport, summary="Daily report of a spot", responses=READINGS_UNAVAILABLE)
def daily_report(
    request: Request,
    spot: Annotated[str, Query(pattern=SLUG.pattern, description="Id of the spot, e.g. `dona-casilda`")],
    day: Annotated[date | None, Query(description="UTC day, `YYYY-MM-DD`. Default: today (UTC)")] = None,
) -> DailyReport:
    """Summarize sensor readings and round accuracy for a spot and UTC day.
    Averages, medians and trends come from InfluxDB; the most misjudged quantities
    come from the rounds played at that spot that day."""
    report_day = day or datetime.now(timezone.utc).date()
    start = datetime.combine(report_day, time.min, tzinfo=timezone.utc)
    stop = start + timedelta(days=1)

    reading_rows = request.app.state.readings.daily(spot, start, stop)
    rounds = request.app.state.repo.rounds_for_analytics(spot, to_iso(start), to_iso(stop))
    game_rows: list[dict[str, Any]] = [
        {
            "quantity": Question(row["question"]).quantity.value,
            "guess": row["guess"],
            "actual": row["actual"],
            "void": row["void"],
            "difficulty": row["difficulty"],
        }
        for row in rounds
    ]
    return DailyReport(
        spot=spot,
        day=report_day,
        readings=summarize_readings(reading_rows),
        game=most_misjudged_quantities(game_rows),
    )
