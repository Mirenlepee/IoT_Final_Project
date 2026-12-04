from datetime import datetime, timezone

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
    assert report["light"]["trend_per_hour"] == 0
