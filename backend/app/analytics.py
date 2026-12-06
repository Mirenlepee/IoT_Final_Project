"""Pure calculations used by the daily sensor and game reports."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean, median
from typing import Any, Mapping, Sequence

from game.logic import Difficulty, Question, base_score

QUANTITIES = ("temperature", "humidity", "light", "distance")
QUESTION_BY_QUANTITY = {
    "temperature": Question.TEMPERATURE,
    "humidity": Question.HUMIDITY,
    "light": Question.LIGHT,
    "distance": Question.DISTANCE_OBJECT,
}


# A slope over a few seconds, multiplied up to an hour, is noise: 16 s of simulated
# data once gave -407 degrees C per hour. Below this span there is no trend to report.
MIN_TREND_SPAN = timedelta(minutes=30)


def _trend_per_hour(points: Sequence[tuple[datetime, float]]) -> float | None:
    """Least-squares slope in units per hour, or None if the readings cover too little time.

    ``points`` must be sorted by time. None means "not enough data", which is not the
    same as 0.0 ("the value is steady").
    """
    if len(points) < 2 or points[-1][0] - points[0][0] < MIN_TREND_SPAN:
        return None
    origin = points[0][0]
    hours = [(timestamp - origin).total_seconds() / 3600 for timestamp, _ in points]
    values = [value for _, value in points]
    mean_hours = mean(hours)
    mean_values = mean(values)
    denominator = sum((hour - mean_hours) ** 2 for hour in hours)
    if denominator == 0:
        return None
    slope = sum(
        (hour - mean_hours) * (value - mean_values)
        for hour, value in zip(hours, values, strict=True)
    ) / denominator
    return round(slope, 4)


def summarize_readings(
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, float | int | None]]:
    """Summarize Influx-style rows containing ``_field``, ``_value`` and ``_time``."""
    grouped: dict[str, list[tuple[datetime, float]]] = defaultdict(list)
    for row in rows:
        quantity = row.get("_field")
        raw_value = row.get("_value")
        raw_time = row.get("_time")
        if quantity not in QUANTITIES or raw_value is None or raw_time is None:
            continue
        timestamp = raw_time if isinstance(raw_time, datetime) else datetime.fromisoformat(
            str(raw_time).replace("Z", "+00:00")
        )
        grouped[str(quantity)].append((timestamp, float(raw_value)))

    report: dict[str, dict[str, float | int | None]] = {}
    for quantity in QUANTITIES:
        points = sorted(grouped.get(quantity, []), key=lambda point: point[0])
        if not points:
            continue
        values = [value for _, value in points]
        report[quantity] = {
            "count": len(values),
            "mean": round(mean(values), 2),
            "median": round(median(values), 2),
            "min": min(values),
            "max": max(values),
            "trend_per_hour": _trend_per_hour(points),
        }
    return report


def most_misjudged_quantities(
    rounds: Sequence[Mapping[str, Any]],
) -> list[dict[str, float | int | str]]:
    """Rank quantities by mean lost base-score points, excluding void rounds."""
    errors: dict[str, list[int]] = defaultdict(list)
    for result in rounds:
        quantity = result.get("quantity")
        guess = result.get("guess")
        actual = result.get("actual")
        if (
            quantity not in QUESTION_BY_QUANTITY
            or guess is None
            or actual is None
            or result.get("void", False)
        ):
            continue
        difficulty = Difficulty(result.get("difficulty", Difficulty.NORMAL))
        score = base_score(QUESTION_BY_QUANTITY[str(quantity)], float(guess), float(actual), difficulty)
        errors[str(quantity)].append(100 - score)
    return [
        {
            "quantity": quantity,
            "mean_misjudgement": round(mean(values), 2),
            "count": len(values),
        }
        for quantity, values in sorted(
            errors.items(), key=lambda item: (-mean(item[1]), item[0])
        )
    ]
