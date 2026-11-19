"""Unit tests for the shared sensor types and helpers (no hardware needed)."""

from __future__ import annotations

import pytest

from station.sensors.base import Reading, StationConfig, in_range, median


def test_reading_as_dict_is_json_friendly() -> None:
    reading = Reading(sensor="light", fields={"light": 428.0}, raw={"raw": 812})
    data = reading.as_dict()
    assert data["sensor"] == "light"
    assert data["fields"] == {"light": 428.0}
    assert data["raw"] == {"raw": 812}
    assert isinstance(data["timestamp"], str)
    assert data["valid"] is True


def test_invalid_reading_requires_an_error() -> None:
    with pytest.raises(ValueError):
        Reading(sensor="light", fields={"light": 0.0}, valid=False)


def test_reading_requires_fields() -> None:
    with pytest.raises(ValueError):
        Reading(sensor="light", fields={})


def test_config_from_env() -> None:
    config = StationConfig.from_env(
        {
            "STATION_SENSOR_MODE": "SIMULATED",
            "STATION_DHT_GPIO": "22",
            "STATION_LIGHT_ADC_CHANNEL": "2",
            "STATION_ULTRASONIC_GPIO": "16",
            "STATION_SAMPLE_INTERVAL_S": "5",
            "STATION_SIM_SEED": "42",
        }
    )
    assert config.mode == "simulated"
    assert config.dht_pin == 22
    assert config.light_channel == 2
    assert config.sample_interval_s == 5.0
    assert config.seed == 42


def test_config_rejects_bad_values() -> None:
    with pytest.raises(ValueError):
        StationConfig(mode="magic")
    with pytest.raises(ValueError):
        StationConfig(sample_interval_s=0)


def test_range_and_median_helpers() -> None:
    assert in_range(5, 0, 10)
    assert not in_range(11, 0, 10)
    assert median([10, 2, 6]) == 6
