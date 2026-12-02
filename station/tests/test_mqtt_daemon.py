"""Tests for the issue #17 telemetry payload and sampler."""

import time
from concurrent.futures import ThreadPoolExecutor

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


class SlowSensor:
    """Counts its reads and notices if two threads are inside at once."""

    def __init__(self, name, **fields):
        self.name = name
        self.fields = tuple(fields)
        self.values = fields
        self.reads = 0
        self.inside = 0
        self.overlapped = False

    def read(self):
        self.reads += 1
        self.inside += 1
        self.overlapped |= self.inside > 1
        time.sleep(0.005)
        self.inside -= 1
        return Reading(self.name, dict(self.values))

    def close(self):
        return None


def slow_daemon():
    sensors = {
        "light": SlowSensor("light", light=500.0),
        "temperature_humidity": SlowSensor("temperature_humidity", temperature=18.0, humidity=60.0),
        "ultrasonic": SlowSensor("ultrasonic", distance=120.0),
    }
    config = DaemonConfig(sample_count=3, rules_enabled=False, sensor=StationConfig(mode="simulated"))
    return StationDaemon(config, sensors), sensors


def test_a_measurement_of_one_quantity_reads_only_its_sensor():
    daemon, sensors = slow_daemon()
    payload = daemon.build_reading(only="humidity")
    assert {kind: s.reads for kind, s in sensors.items()} == {
        "light": 0, "temperature_humidity": 3, "ultrasonic": 0,
    }
    assert payload["values"] == {"temperature": 18.0, "humidity": 60.0, "light": None, "distance": None}
    assert payload["status"]["humidity"] == "ok"


def test_two_threads_never_read_a_sensor_at_the_same_time():
    daemon, sensors = slow_daemon()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(daemon.build_reading, [None, "distance", "light"]))
    assert not any(s.overlapped for s in sensors.values())
