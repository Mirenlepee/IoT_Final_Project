"""Tests for the read_sensors.py CLI (no hardware needed).

The script lives outside the package, so it is loaded by path. The tests use a
fake factory to check that --sensors only builds the selected drivers and that
a failing driver closes whatever was already built.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from station.sensors.base import Reading

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "read_sensors.py"


def load_cli() -> Any:
    spec = importlib.util.spec_from_file_location("read_sensors_cli", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSensor:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.closed = False
        self.readings = 0

    def read(self) -> Reading:
        self.readings += 1
        return Reading(sensor=self.kind, fields={"value": float(self.readings)})

    def close(self) -> None:
        self.closed = True


def test_only_selected_sensors_are_built(monkeypatch) -> None:
    cli = load_cli()
    built = []

    def fake_build(kind, config):
        built.append(kind)
        return FakeSensor(kind)

    monkeypatch.setattr(cli, "build_sensor", fake_build)
    assert cli.main(["--mode", "simulated", "--sensors", "ultrasonic", "--json"]) == 0
    assert built == ["ultrasonic"]


def test_failing_sensor_closes_the_ones_already_built(monkeypatch, capsys) -> None:
    cli = load_cli()
    first = FakeSensor("light")

    def fake_build(kind, config):
        if kind == "temperature_humidity":
            raise OSError("[Errno 121] Remote I/O error")
        return first

    monkeypatch.setattr(cli, "build_sensor", fake_build)
    argv = ["--mode", "hardware", "--sensors", "light", "temperature_humidity"]
    assert cli.main(argv) == 1
    assert first.closed
    assert "could not initialise temperature_humidity" in capsys.readouterr().err


def test_all_sensors_are_closed_after_reading(monkeypatch) -> None:
    cli = load_cli()
    sensors = []

    def fake_build(kind, config):
        sensor = FakeSensor(kind)
        sensors.append(sensor)
        return sensor

    monkeypatch.setattr(cli, "build_sensor", fake_build)
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    assert cli.main(["--mode", "simulated", "--count", "2", "--interval", "1", "--json"]) == 0
    assert len(sensors) == 3
    assert all(sensor.closed and sensor.readings == 2 for sensor in sensors)
