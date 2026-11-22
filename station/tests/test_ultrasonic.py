"""Tests for the ultrasonic driver: conversion, medians and rejection."""

from __future__ import annotations

from station.sensors.ultrasonic import UltrasonicSensor, echo_us_to_cm


class FakeRanger:
    def __init__(self, values):
        self.values = list(values)
        self.index = 0
        self.closed = False

    @property
    def distance(self):
        if self.index >= len(self.values):
            raise TimeoutError("echo timeout")
        value = self.values[self.index]
        self.index += 1
        if isinstance(value, Exception):
            raise value
        return value

    def close(self):
        self.closed = True


def make_sensor(values, samples=None):
    ranger = FakeRanger(values)
    kwargs = {"ranger_factory": lambda pin: ranger}
    if samples is not None:
        kwargs["samples"] = samples
    sensor = UltrasonicSensor(**kwargs)
    return sensor, ranger


def test_echo_conversion() -> None:
    assert echo_us_to_cm(5800) == 100.0
    assert echo_us_to_cm(10204) > 170.0


def test_median_of_samples_is_reported(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.ultrasonic.time.sleep", lambda _: None)
    sensor, _ = make_sensor([1.76, 1.75, 1.77, 1.76, 1.80])
    reading = sensor.read()
    assert reading.valid
    assert reading.fields["distance"] == 176.0
    assert reading.raw["samples"] == 5


def test_outliers_are_dropped(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.ultrasonic.time.sleep", lambda _: None)
    # 0.1 cm and 500 cm are outside the ranger's spec.
    sensor, _ = make_sensor([1.76, 0.001, 5.0, 1.75, 1.77])
    reading = sensor.read()
    assert reading.valid
    assert reading.fields["distance"] == 176.0
    assert reading.raw["rejected"] == 2


def test_timeouts_produce_invalid_reading(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.ultrasonic.time.sleep", lambda _: None)
    sensor, _ = make_sensor([TimeoutError("echo timeout")], samples=5)
    reading = sensor.read()
    assert not reading.valid
    assert "too few valid" in reading.error


def test_injected_ranger_is_not_closed(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.ultrasonic.time.sleep", lambda _: None)
    sensor, ranger = make_sensor([1.76])
    sensor.close()
    assert not ranger.closed
