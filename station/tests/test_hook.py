"""The daemon integration point: reading -> verdict (#21) -> rules -> outputs."""

from station.rules import RecordingActuators, RuleEngine, Timing
from station.rules.hook import ConditionsRules


def reading(light=20000.0, temperature=18.0, humidity=60.0):
    return {
        "v": 1, "station_id": "simulator", "spot_id": "demo", "ts": "2026-11-17T10:00:00.000Z",
        "seq": 0, "simulated": True,
        "values": {"temperature": temperature, "humidity": humidity, "light": light, "distance": None},
        "status": {"temperature": "ok", "humidity": "ok", "light": "ok", "distance": "unavailable"},
    }


def make_rules():
    outputs = RecordingActuators()
    return ConditionsRules(RuleEngine(outputs, timing=Timing(confirm_worse=1, confirm_better=1))), outputs


def test_covering_the_light_sensor_turns_the_led_on_and_beeps():
    rules, outputs = make_rules()
    rules.on_reading(reading())
    trigger = rules.on_reading(reading(light=30))
    assert trigger.rule == "poor"
    assert outputs.calls == [("led", "off"), ("led", "on"), ("sound", "beep_twice")]


def test_warming_the_temperature_sensor_is_poor():
    rules, _ = make_rules()
    rules.on_reading(reading())
    assert rules.on_reading(reading(temperature=31)).rule == "poor"


def test_mild_change_is_fair():
    rules, outputs = make_rules()
    rules.on_reading(reading())
    assert rules.on_reading(reading(light=500)).rule == "fair"
    assert outputs.calls[-1] == ("led", "blink_slow")


def test_all_sensors_failing_is_unknown_and_off():
    rules, outputs = make_rules()
    rules.on_reading(reading(light=30))
    trigger = rules.on_reading(reading(light=None, temperature=None, humidity=None))
    assert trigger.rule == "unknown"
    assert outputs.calls[-1] == ("led", "off")


def test_for_station_simulated_uses_fake_outputs():
    rules = ConditionsRules.for_station(simulated=True)
    assert isinstance(rules.engine.actuators, RecordingActuators)
