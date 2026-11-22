"""Tests for the issue #17 telemetry payload and sampler."""

from station.daemon.mqtt_daemon import DaemonConfig, StationDaemon, classify_error
from station.sensors import Reading, StationConfig


class FakeSensor:
    def __init__(self, name, readings):
        self.name = name
        self.fields = tuple(readings[0].fields)
        self._readings = iter(readings)

    def read(self):
        return next(self._readings)

    def close(self):
        return None


def test_build_reading_uses_medians_and_schema_shape():
    sensor_config = StationConfig(mode="simulated", sample_interval_s=10)
    config = DaemonConfig(
        station_id="station-01",
        spot_id="dona-casilda",
        sample_count=3,
        sensor=sensor_config,
    )
    sensors = {
        "light": FakeSensor(
            "light",
            [
                Reading("light", {"light": 100}),
                Reading("light", {"light": 300}),
                Reading("light", {"light": 200}),
            ],
        ),
        "temperature_humidity": FakeSensor(
            "temperature_humidity",
            [
                Reading("temperature_humidity", {"temperature": 20, "humidity": 50}),
                Reading("temperature_humidity", {"temperature": 22, "humidity": 52}),
                Reading("temperature_humidity", {"temperature": 21, "humidity": 51}),
            ],
        ),
        "ultrasonic": FakeSensor(
            "ultrasonic",
            [
                Reading("ultrasonic", {"distance": 30}),
                Reading("ultrasonic", {"distance": 40}),
                Reading("ultrasonic", {"distance": 35}),
            ],
        ),
    }

    payload = StationDaemon(config, sensors).build_reading()

    assert payload["v"] == 1
    assert payload["station_id"] == "station-01"
    assert payload["seq"] == 0
    assert payload["simulated"] is True
    assert payload["values"] == {
        "temperature": 21,
        "humidity": 51,
        "light": 200,
        "distance": 35,
    }
    assert payload["status"] == {
        "temperature": "ok",
        "humidity": "ok",
        "light": "ok",
        "distance": "ok",
    }
    assert payload["ts"].endswith("Z")


def test_build_reading_marks_invalid_sensor_values_null():
    config = DaemonConfig(
        station_id="station-01",
        spot_id="dona-casilda",
        sample_count=1,
        sensor=StationConfig(mode="simulated"),
    )
    sensors = {
        "light": FakeSensor(
            "light",
            [Reading("light", {"light": 0}, valid=False, error="ADC saturated")],
        ),
    }

    payload = StationDaemon(config, sensors).build_reading()

    assert payload["values"]["light"] is None
    assert payload["status"]["light"] == "out_of_range"
    assert payload["status"]["temperature"] == "unavailable"


def test_error_classification():
    assert classify_error("temperature outside physical range") == "out_of_range"
    assert classify_error("I2C timeout") == "error"
