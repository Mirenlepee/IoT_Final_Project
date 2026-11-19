"""The simulated mode must be deterministic and match the hardware field names."""

from __future__ import annotations

from station.sensors import SimulatedSensor, StationConfig, build_all, build_sensor
from station.sensors.base import SENSOR_KINDS


def test_simulated_sensor_is_seeded() -> None:
    first = SimulatedSensor("light", seed=7)
    second = SimulatedSensor("light", seed=7)
    assert [first.read().fields for _ in range(3)] == [
        second.read().fields for _ in range(3)
    ]


def test_simulated_fields_match_influx_fields() -> None:
    assert SimulatedSensor("light").fields == ("light",)
    assert set(SimulatedSensor("temperature_humidity").fields) == {
        "temperature",
        "humidity",
    }
    assert SimulatedSensor("ultrasonic").fields == ("distance",)


def test_simulated_values_stay_in_range() -> None:
    sensor = SimulatedSensor("temperature_humidity", seed=3)
    for _ in range(50):
        fields = sensor.read().fields
        assert 15.0 <= fields["temperature"] <= 25.0
        assert 40.0 <= fields["humidity"] <= 80.0


def test_scenario_overrides_ranges() -> None:
    sensor = SimulatedSensor("light", seed=1, scenario="night")
    assert all(0 <= reading["light"] <= 5 for reading in (sensor.read().fields for _ in range(20)))


def test_factory_uses_simulation_off_the_pi() -> None:
    config = StationConfig(mode="simulated")
    assert isinstance(build_sensor("ultrasonic", config), SimulatedSensor)
    assert set(build_all(config)) == set(SENSOR_KINDS)


def test_factory_rejects_unknown_kind() -> None:
    import pytest

    with pytest.raises(ValueError):
        build_sensor("humidity_only")
