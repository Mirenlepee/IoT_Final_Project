"""Tests for the light sensor and its lux calibration (no Pi required)."""

from __future__ import annotations

import pytest

from station.sensors.light import (
    ADC_MAX,
    LightCalibration,
    LightSensor,
    fit_power_law,
    load_calibration,
    raw_to_lux,
    save_calibration,
)


class FakeADC:
    def __init__(self, readings: list[tuple[int, int, float]]) -> None:
        self.readings = readings
        self.index = 0

    def read(self, channel: int) -> tuple[int, int, float]:
        reading = self.readings[self.index % len(self.readings)]
        self.index += 1
        return reading


def test_power_law_fit_recovers_known_coefficients() -> None:
    pairs = [(raw, 2.0 * raw ** 1.5) for raw in (10, 100, 500, 2000, 3500)]
    calibration = fit_power_law(pairs)
    assert calibration.a == pytest.approx(2.0, rel=1e-9)
    assert calibration.b == pytest.approx(1.5, rel=1e-9)
    assert calibration.r2 == pytest.approx(1.0)
    assert calibration.n == 5
    assert not calibration.provisional


def test_conversion_is_monotonic_and_uses_the_calibration() -> None:
    calibration = LightCalibration(a=2.0, b=1.5)
    assert raw_to_lux(100, calibration) == pytest.approx(2000.0)
    assert raw_to_lux(200, calibration) > raw_to_lux(100, calibration)


def test_calibration_round_trip(tmp_path) -> None:
    path = tmp_path / "nested" / "light.json"
    calibration = fit_power_law([(100, 500), (1000, 5000), (3000, 20000)])
    save_calibration(path, calibration)
    loaded = load_calibration(path)
    assert loaded is not None
    assert loaded.a == pytest.approx(calibration.a)
    assert loaded.b == pytest.approx(calibration.b)


def test_missing_calibration_returns_none(tmp_path) -> None:
    assert load_calibration(tmp_path / "missing.json") is None


def test_sensor_returns_lux_and_raw_values(tmp_path) -> None:
    adc = FakeADC([(800, 1300, 39.0)] * 5)
    # Use a path that cannot exist: asserting on the repository's default path
    # made the test fail as soon as a calibration file was committed.
    sensor = LightSensor(adc=adc, calibration_path=tmp_path / "missing.json")
    reading = sensor.read()
    assert reading.valid
    assert set(reading.fields) == {"light"}
    assert reading.fields["light"] > 0
    assert reading.raw["adc"] == 800
    assert not reading.calibrated, "missing file -> provisional curve"


def test_sensor_uses_a_saved_calibration(tmp_path) -> None:
    path = tmp_path / "light.json"
    save_calibration(path, LightCalibration(a=2.0, b=1.5))
    sensor = LightSensor(adc=FakeADC([(100, 0, 0)] * 5), calibration_path=path)
    reading = sensor.read()
    assert reading.calibrated
    assert reading.fields["light"] == pytest.approx(2000.0, rel=1e-3)


def test_sensor_rejects_saturation() -> None:
    sensor = LightSensor(adc=FakeADC([(ADC_MAX, 3300, 100.0)] * 3))
    reading = sensor.read()
    assert not reading.valid
    assert "saturated" in reading.error


def test_sensor_returns_invalid_reading_when_adc_fails() -> None:
    class BrokenADC:
        def read(self, channel):
            raise OSError("bus gone")

    sensor = LightSensor(adc=BrokenADC())
    reading = sensor.read()
    assert not reading.valid
    assert "bus gone" in reading.error
