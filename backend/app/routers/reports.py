"""Daily sensor and game analytics."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from app.analytics import most_misjudged_quantities, summarize_readings
from app.readings_store import SLUG
from game import Question
from storage import to_iso

router = APIRouter(prefix="/reports", tags=["reports"])


class GameMisjudgement(BaseModel):
    quantity: str
    mean_misjudgement: float
    count: int


class DailyReport(BaseModel):
    spot: str
    day: date
    readings: dict[str, dict[str, float | int | None]]
    game: list[GameMisjudgement]


@router.get("/daily", response_model=DailyReport)
def daily_report(
    request: Request,
    spot: str = Query(pattern=SLUG.pattern),
    day: date | None = None,
) -> DailyReport:
    """Summarize sensor readings and round accuracy for a spot and UTC day."""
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
