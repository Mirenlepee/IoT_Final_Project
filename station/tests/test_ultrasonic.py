"""Tests for the ultrasonic driver: conversion, medians and rejection."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from station.daemon.mqtt_daemon import classify_error
from station.sensors import StationConfig, build_sensor
from station.sensors.ultrasonic import GroveRanger, UltrasonicSensor, echo_us_to_cm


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


# --- The one-pin driver, on gpiozero's mock pins -------------------------------------


class EchoLine:
    """The SIG wire with a ranger on it: after the trigger it answers with a pulse.

    Time only moves when the driver looks at the clock, 1 us each time.
    """

    def __init__(self, echo_us, delay_us=500):
        self.now_us = 0
        self.echo_us = echo_us
        self.delay_us = delay_us
        self.function = "input"
        self.written = []
        self.released_at = None

    def clock_ns(self):
        self.now_us += 1
        return self.now_us * 1000

    @property
    def state(self):
        if self.function == "output":
            return self.written[-1] if self.written else False
        if self.released_at is None:
            self.released_at = self.now_us
        elapsed = self.now_us - self.released_at
        return self.echo_us is not None and self.delay_us <= elapsed < self.delay_us + self.echo_us

    @state.setter
    def state(self, value):
        assert self.function == "output", "the line is driven only while it is an output"
        self.written.append(bool(value))


@pytest.fixture
def mock_pins(monkeypatch):
    gpiozero = pytest.importorskip("gpiozero")
    from gpiozero.pins.mock import MockFactory

    factory = MockFactory()
    monkeypatch.setattr(gpiozero.Device, "pin_factory", factory)
    return factory


def ranger_on(line):
    device = SimpleNamespace(pin=line, close=lambda: None)
    return GroveRanger(16, device=device, clock_ns=line.clock_ns)


def test_the_real_driver_opens_the_single_pin(mock_pins):
    # gpiozero's DistanceSensor raised GPIOPinInUse here, so the station never started.
    sensor = build_sensor("ultrasonic", StationConfig(mode="hardware"))
    assert isinstance(sensor, UltrasonicSensor)
    sensor.close()
    GroveRanger(16).close()  # the pin was released


def test_ranger_triggers_then_times_the_echo():
    line = EchoLine(echo_us=5800)  # 100 cm
    assert ranger_on(line).distance == pytest.approx(1.0, abs=0.001)
    assert line.written == [False, True, False]
    assert line.function == "input"


@pytest.mark.parametrize("echo_us, message", [(None, "no echo"), (60_000, "nothing in range")])
def test_ranger_gives_up(echo_us, message):
    with pytest.raises(TimeoutError, match=message):
        ranger_on(EchoLine(echo_us=echo_us)).distance  # noqa: B018 - reading it is what raises


def test_a_silent_line_is_an_invalid_reading(mock_pins):
    sensor = UltrasonicSensor(pin=16)  # mock pins never answer
    reading = sensor.read()
    assert not reading.valid and "no echo" in reading.error
    # An unplugged sensor is a fault, not "nothing within range".
    assert classify_error(reading.error) == "error"
    sensor.close()
