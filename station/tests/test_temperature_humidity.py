"""Tests for the DHT11 driver: retries, validation and lifecycle."""

from __future__ import annotations

import pytest

from station.sensors.temperature_humidity import TemperatureHumiditySensor


class FakeDHT:
    def __init__(self, values):
        self.values = list(values)
        self.index = 0
        self.exited = False

    @property
    def temperature(self):
        return self._next()[0]

    @property
    def humidity(self):
        return self._next()[1]

    def _next(self):
        value = self.values[min(self.index, len(self.values) - 1)]
        self.index += 1
        return value

    def exit(self):
        self.exited = True


class FlakyDHT(FakeDHT):
    """Raises RuntimeError on the first N accesses, then behaves normally."""

    def __init__(self, failures, value):
        super().__init__([value])
        self.failures = failures

    def _next(self):
        if self.failures > 0:
            self.failures -= 1
            raise RuntimeError("missing pulse")
        return super()._next()


def make_sensor(dht, **kwargs):
    return TemperatureHumiditySensor(sensor_factory=lambda pin: dht, **kwargs)


def test_reads_temperature_and_humidity(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.temperature_humidity.time.sleep", lambda _: None)
    sensor = make_sensor(FlakyDHT(2, (19.4, 61.0)), retries=3)
    reading = sensor.read()
    assert reading.valid
    assert reading.fields == {"temperature": 19.4, "humidity": 61.0}
    assert reading.raw["attempt"] == 3


def test_persistent_failure_returns_invalid_reading(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.temperature_humidity.time.sleep", lambda _: None)
    sensor = make_sensor(FlakyDHT(10, (20.0, 50.0)), retries=3)
    reading = sensor.read()
    assert not reading.valid
    assert "attempt 3" in reading.error


def test_empty_reading_is_retried(monkeypatch) -> None:
    monkeypatch.setattr("station.sensors.temperature_humidity.time.sleep", lambda _: None)
    dht = FakeDHT([(None, None), (21.0, 55.0)])
    sensor = make_sensor(dht, retries=2)
    assert sensor.read().valid


def test_out_of_spec_values_are_flagged() -> None:
    sensor = make_sensor(FakeDHT([(60.0, 50.0)]))
    reading = sensor.read()
    assert not reading.valid
    assert "DHT11 specification" in reading.error


def test_injected_sensor_is_not_closed_by_us() -> None:
    dht = FakeDHT([(20.0, 50.0)])
    sensor = make_sensor(dht)
    sensor.close()
    assert not dht.exited


def test_min_interval_matches_dht11() -> None:
    assert TemperatureHumiditySensor.min_interval_s == 2.0
