from datetime import datetime, timedelta, timezone

from app.analytics import most_misjudged_quantities, summarize_readings


def test_daily_summary_calculates_statistics_and_hourly_trend():
    rows = [
        {"_field": "temperature", "_value": 10, "_time": datetime(2026, 12, 1, 0, tzinfo=timezone.utc)},
        {"_field": "temperature", "_value": 14, "_time": datetime(2026, 12, 1, 2, tzinfo=timezone.utc)},
        {"_field": "temperature", "_value": 12, "_time": datetime(2026, 12, 1, 1, tzinfo=timezone.utc)},
        {"_field": "humidity", "_value": None, "_time": datetime(2026, 12, 1, 0, tzinfo=timezone.utc)},
        {"_field": "other", "_value": 99, "_time": datetime(2026, 12, 1, 0, tzinfo=timezone.utc)},
    ]

    assert summarize_readings(rows) == {
        "temperature": {
            "count": 3,
            "mean": 12,
            "median": 12,
            "min": 10,
            "max": 14,
            "trend_per_hour": 2.0,
        }
    }


def test_misjudgement_ranks_quantities_and_ignores_void_rounds():
    rounds = [
        {"quantity": "temperature", "guess": 18, "actual": 18},
        {"quantity": "light", "guess": 1000, "actual": 2000},
        {"quantity": "humidity", "guess": 50, "actual": None, "void": True},
    ]

    assert most_misjudged_quantities(rounds) == [
        {"quantity": "light", "mean_misjudgement": 100.0, "count": 1},
        {"quantity": "temperature", "mean_misjudgement": 0.0, "count": 1},
    ]


def test_daily_summary_accepts_iso_timestamps():
    report = summarize_readings([
        {"_field": "light", "_value": 100, "_time": "2026-12-01T12:00:00Z"}
    ])

    assert report["light"]["count"] == 1
    assert report["light"]["trend_per_hour"] is None


def _readings(minutes, values):
    return [
        {"_field": "temperature", "_value": value, "_time": datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
         + timedelta(minutes=minute)}
        for minute, value in zip(minutes, values, strict=True)
    ]


def test_trend_is_not_reported_for_a_window_of_seconds():
    # 16 s of readings that rise 2 degrees: extrapolated to an hour this would be 450 degrees/h.
    rows = [{"_field": "temperature", "_value": 18 + i * 0.25, "_time": datetime(2026, 12, 1, 10, 0, 2 * i,
                                                                                 tzinfo=timezone.utc)}
            for i in range(9)]

    assert summarize_readings(rows)["temperature"]["trend_per_hour"] is None


def test_trend_needs_the_readings_to_cover_at_least_half_an_hour():
    assert summarize_readings(_readings([0, 29], [10, 11]))["temperature"]["trend_per_hour"] is None
    assert summarize_readings(_readings([0, 30], [10, 11]))["temperature"]["trend_per_hour"] == 2.0


def test_a_steady_value_over_a_long_window_is_zero_not_missing():
    assert summarize_readings(_readings([0, 30, 60], [12, 12, 12]))["temperature"]["trend_per_hour"] == 0.0
