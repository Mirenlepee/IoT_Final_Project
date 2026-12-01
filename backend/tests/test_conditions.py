"""Tests of the walk conditions verdict (docs/conditions.md, #21)."""

import json
from pathlib import Path

import pytest

from conditions import THRESHOLDS, Level, classify, grafana_thresholds

GOOD, FAIR, POOR, UNKNOWN = Level.GOOD, Level.FAIR, Level.POOR, Level.UNKNOWN

# A pleasant afternoon: every sensor factor is good.
NICE = {"temperature": 18.0, "humidity": 60.0, "light": 20000.0, "distance": 150.0}


def with_(**changes):
    return {**NICE, **changes}


# --- One factor at a time: every band edge -----------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [(-3, POOR), (4.9, POOR), (5, FAIR), (11.9, FAIR), (12, GOOD), (23.9, GOOD),
     (24, FAIR), (29.9, FAIR), (30, POOR), (38, POOR)],
)
def test_temperature_bands(value, expected):
    assert classify(with_(temperature=value)).level is expected


@pytest.mark.parametrize(
    "value, expected",
    [(10, POOR), (19.9, POOR), (20, FAIR), (29.9, FAIR), (30, GOOD), (79.9, GOOD),
     (80, FAIR), (94.9, FAIR), (95, POOR), (100, POOR)],
)
def test_humidity_bands(value, expected):
    assert classify(with_(humidity=value)).level is expected


@pytest.mark.parametrize(
    "value, expected",
    [(0, POOR), (99, POOR), (100, FAIR), (999, FAIR), (1000, GOOD), (100_000, GOOD)],
)
def test_light_bands(value, expected):
    assert classify(with_(light=value)).level is expected


@pytest.mark.parametrize("value, expected", [(0, GOOD), (5.9, GOOD), (6, FAIR), (7.9, FAIR), (8, POOR), (11, POOR)])
def test_uv_bands(value, expected):
    assert classify(NICE, uv_index=value).level is expected


def test_distance_does_not_affect_the_verdict():
    assert classify(with_(distance=0)).level is GOOD
    assert classify(with_(distance=None)).missing == ()


# --- Combined verdict ---------------------------------------------------------


def test_all_good_has_no_reasons():
    verdict = classify(NICE)
    assert verdict.level is GOOD
    assert verdict.reasons == ()
    assert verdict.missing == ()


def test_worst_factor_wins_and_poor_reasons_come_first():
    verdict = classify(with_(temperature=8, light=50))  # cold (fair) + dark (poor)
    assert verdict.level is POOR
    assert [(r.factor, r.level, r.code) for r in verdict.reasons] == [
        ("light", POOR, "dark_poor"),
        ("temperature", FAIR, "cold_fair"),
    ]


def test_two_fair_factors_stay_fair():
    assert classify(with_(temperature=10, humidity=85)).level is FAIR


def test_hot_and_humid_is_poor():
    verdict = classify(with_(temperature=27, humidity=70))
    assert verdict.level is POOR
    assert "muggy_poor" in [r.code for r in verdict.reasons]


@pytest.mark.parametrize("temperature, humidity", [(26.9, 90), (32, 69.9)])
def test_muggy_needs_both_conditions(temperature, humidity):
    codes = [r.code for r in classify(with_(temperature=temperature, humidity=humidity)).reasons]
    assert "muggy_poor" not in codes


# --- Air quality (Open Data Euskadi labels) -----------------------------------


@pytest.mark.parametrize(
    "label, expected",
    [("Muy buena", GOOD), ("Buena", GOOD), ("Regular", FAIR), ("Malo", POOR),
     ("Muy desfavorable", POOR), ("  buena ", GOOD)],
)
def test_air_quality_labels(label, expected):
    assert classify(NICE, air_quality=label).level is expected


@pytest.mark.parametrize("label", ["Sin datos", "something new"])
def test_unknown_air_quality_label_is_missing_not_poor(label):
    verdict = classify(NICE, air_quality=label)
    assert verdict.level is GOOD
    assert verdict.missing == ("air_quality",)


# --- Missing data ---------------------------------------------------------------


def test_missing_sensor_is_listed_and_ignored():
    verdict = classify(with_(humidity=None, light=50))
    assert verdict.level is POOR
    assert verdict.missing == ("humidity",)


def test_no_data_at_all_is_unknown():
    verdict = classify({"temperature": None, "humidity": None, "light": None, "distance": None})
    assert verdict.level is UNKNOWN
    assert verdict.missing == ("temperature", "humidity", "light")


def test_external_data_alone_gives_a_verdict():
    verdict = classify({}, air_quality="Regular")
    assert verdict.level is FAIR


# --- The examples table of docs/conditions.md --------------------------------------

# (temperature, humidity, light, uv, air quality, verdict, reason codes, missing)
DOC_EXAMPLES = [
    (18, 60, 20000, None, None, GOOD, [], []),
    (8, 60, 50, None, None, POOR, ["dark_poor", "cold_fair"], []),
    (10, 85, 20000, None, None, FAIR, ["cold_fair", "humid_fair"], []),
    (27, 70, 20000, None, None, POOR, ["muggy_poor", "hot_fair"], []),
    (18, 60, 20000, 6.5, "Buena", FAIR, ["uv_fair"], []),
    (18, None, 50, None, "Sin datos", POOR, ["dark_poor"], ["humidity", "air_quality"]),
    (None, None, None, None, None, UNKNOWN, [], ["temperature", "humidity", "light"]),
]


@pytest.mark.parametrize("t, h, light, uv, aq, level, codes, missing", DOC_EXAMPLES)
def test_doc_examples(t, h, light, uv, aq, level, codes, missing):
    verdict = classify({"temperature": t, "humidity": h, "light": light}, air_quality=aq, uv_index=uv)
    assert verdict.level is level
    assert [r.code for r in verdict.reasons] == codes
    assert list(verdict.missing) == missing


# --- Input formats and output -----------------------------------------------------


def test_accepts_a_whole_sensor_reading_from_the_schema_example():
    example = Path(__file__).parents[2] / "docs" / "schemas" / "examples" / "sensor-reading.json"
    if not example.exists():
        pytest.skip("schema example not merged yet (#13)")
    reading = json.loads(example.read_text(encoding="utf-8"))
    assert classify(reading) == classify(reading["values"])


def test_accepts_a_reading_with_values_object():
    assert classify({"station_id": "station-01", "values": with_(light=50)}).level is POOR


def test_to_dict_is_json_ready():
    data = classify(with_(temperature=31), air_quality="Regular").to_dict()
    json.dumps(data)  # must not raise
    assert data["level"] == "poor"
    assert data["reasons"][0] == {
        "factor": "temperature", "level": "poor", "code": "hot_poor",
        "message": "It is hot", "value": 31,
    }
    assert data["reasons"][1]["code"] == "air_quality_fair"


# --- Grafana thresholds come from the same bands ---------------------------------


def test_grafana_thresholds_for_temperature():
    assert grafana_thresholds("temperature") == {
        "mode": "absolute",
        "steps": [
            {"color": "red", "value": None},
            {"color": "yellow", "value": 5},
            {"color": "green", "value": 12},
            {"color": "yellow", "value": 24},
            {"color": "red", "value": 30},
        ],
    }


@pytest.mark.parametrize("factor", list(THRESHOLDS))
def test_grafana_colours_match_the_verdict(factor):
    """At and just below every edge, Grafana and classify agree."""
    colours = {"green": GOOD, "yellow": FAIR, "red": POOR}
    steps = grafana_thresholds(factor)["steps"]
    for i, step in enumerate(steps[1:], start=1):
        edge = step["value"]
        assert THRESHOLDS[factor].classify(edge)[0] is colours[step["color"]]
        assert THRESHOLDS[factor].classify(edge - 0.01)[0] is colours[steps[i - 1]["color"]]
