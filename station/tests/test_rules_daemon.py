"""The actuator rules (#22) running inside the station daemon (#17)."""

import logging

from station.daemon.mqtt_daemon import DaemonConfig, StationDaemon
from station.rules import RecordingActuators, RuleEngine, Timing
from station.rules.hook import ConditionsRules
from station.sensors import Reading, StationConfig


class ConstantSensor:
    """Returns the same valid reading every time (the daemon takes several samples)."""

    def __init__(self, name, **fields):
        self.name = name
        self.fields = tuple(fields)
        self.values = fields

    def read(self):
        return Reading(sensor=self.name, fields=dict(self.values), valid=True)

    def close(self):
        return None


def make_daemon(light=20000.0, rules=None, **config):
    sensors = {
        "light": ConstantSensor("light", light=light),
        "temperature_humidity": ConstantSensor("temperature_humidity", temperature=18.0, humidity=60.0),
        "ultrasonic": ConstantSensor("ultrasonic", distance=150.0),
    }
    daemon_config = DaemonConfig(sample_count=1, sensor=StationConfig(mode="simulated"), **config)
    return StationDaemon(daemon_config, sensors=sensors, rules=rules)


def recording_rules():
    outputs = RecordingActuators()
    engine = RuleEngine(outputs, timing=Timing(confirm_worse=1, confirm_better=1))
    return ConditionsRules(engine), outputs


def test_daemon_builds_the_rules_by_default_with_simulated_outputs():
    daemon = make_daemon()
    assert isinstance(daemon.rules, ConditionsRules)
    assert isinstance(daemon.rules.engine.actuators, RecordingActuators)
    daemon.close()


def test_rules_can_be_disabled_from_the_environment():
    assert DaemonConfig.from_env({"STATION_RULES": "0"}).rules_enabled is False
    assert DaemonConfig.from_env({}).rules_enabled is True
    assert make_daemon(rules_enabled=False).rules is None


def test_covering_the_light_sensor_turns_the_led_on():
    rules, outputs = recording_rules()
    daemon = make_daemon(rules=rules)
    daemon.apply_rules(daemon.build_reading())            # daylight: good
    daemon.sensors["light"].values["light"] = 30.0          # sensor covered
    daemon.apply_rules(daemon.build_reading())
    assert rules.engine.active.name == "poor"
    assert outputs.calls[-2:] == [("led", "on"), ("sound", "beep_twice")]


class BrokenRules:
    def on_reading(self, reading):
        raise RuntimeError("LED unplugged")

    def close(self):
        pass


def test_a_failing_rule_never_stops_the_telemetry(caplog):
    daemon = make_daemon(rules=BrokenRules())
    reading = daemon.build_reading()
    with caplog.at_level(logging.ERROR):
        daemon.apply_rules(reading)                         # must not raise
    assert "LED unplugged" in caplog.text
    assert daemon.build_reading()["seq"] == 1               # sampling goes on


def test_gpio_failure_falls_back_to_simulated_outputs(monkeypatch):
    import station.rules.hook as hook

    def broken_gpio():
        raise RuntimeError("no GPIO on this computer")

    monkeypatch.setattr(hook, "GpioActuators", broken_gpio)
    rules = ConditionsRules.for_station(simulated=False)
    assert isinstance(rules.engine.actuators, RecordingActuators)
