"""Tests of the actuator rule engine (#22)."""

import logging

import pytest

from station.rules import (
    DEFAULT_RULES_CONFIG,
    RecordingActuators,
    Rule,
    RuleEngine,
    Timing,
    rules_from_config,
)


class FakeClock:
    """Manual clock, in seconds."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def outputs():
    return RecordingActuators()


@pytest.fixture
def engine(outputs, clock):
    return RuleEngine(outputs, clock=clock)


def feed(engine, clock, levels, every=10.0):
    """One verdict every `every` seconds, like the daemon. Returns the triggers."""
    triggers = []
    for level in levels:
        trigger = engine.update(level)
        if trigger:
            triggers.append(trigger)
        clock.advance(every)
    return triggers


# --- Default rules -------------------------------------------------------------


def test_first_reading_is_applied_at_once(engine, outputs):
    trigger = engine.update("good")
    assert trigger.rule == "good"
    assert trigger.previous is None
    assert outputs.calls == [("led", "off")]


def test_poor_turns_led_on_and_beeps(engine, outputs, clock):
    feed(engine, clock, ["good", "poor", "poor"])
    assert engine.active.name == "poor"
    assert outputs.calls[-2:] == [("led", "on"), ("sound", "beep_twice")]


def test_fair_blinks_slowly_without_sound(engine, outputs, clock):
    feed(engine, clock, ["good", "fair", "fair"])
    assert engine.active.name == "fair"
    assert outputs.calls[-1] == ("led", "blink_slow")
    assert ("sound", "beep_twice") not in outputs.calls


def test_unknown_switches_everything_off(engine, outputs, clock):
    feed(engine, clock, ["poor"] + ["unknown"] * 6)
    assert engine.active.name == "unknown"
    assert outputs.calls[-1] == ("led", "off")


# --- Hysteresis ------------------------------------------------------------------


def test_getting_worse_needs_two_readings(engine, clock):
    feed(engine, clock, ["good", "poor"])
    assert engine.active.name == "good"
    feed(engine, clock, ["poor"])
    assert engine.active.name == "poor"


def test_getting_better_needs_six_readings(engine, clock):
    feed(engine, clock, ["poor"] + ["good"] * 5)
    assert engine.active.name == "poor"
    feed(engine, clock, ["good"])
    assert engine.active.name == "good"


def test_flapping_around_a_threshold_does_not_toggle_the_led(engine, outputs, clock):
    triggers = feed(engine, clock, ["good", "fair", "good", "fair", "good", "fair", "good"])
    assert [t.rule for t in triggers] == ["good"]  # only the initial one
    assert outputs.calls == [("led", "off")]


def test_a_different_reading_restarts_the_confirmation(engine, clock):
    # poor, fair, poor: never two equal readings in a row, so no change.
    feed(engine, clock, ["good", "poor", "fair", "poor", "fair"])
    assert engine.active.name == "good"


def test_returning_to_the_active_rule_cancels_a_pending_change(engine, clock):
    feed(engine, clock, ["poor"] + ["good"] * 5 + ["poor"] + ["good"] * 5)
    assert engine.active.name == "poor"


def test_timing_is_configurable(outputs, clock):
    engine = RuleEngine(outputs, timing=Timing(confirm_worse=1, confirm_better=1), clock=clock)
    feed(engine, clock, ["good", "poor", "good"])
    assert [t.rule for t in engine.history] == ["good", "poor", "good"]


# --- Sound cooldown ------------------------------------------------------------------


def test_sound_is_not_repeated_within_the_cooldown(outputs, clock):
    engine = RuleEngine(outputs, timing=Timing(confirm_worse=1, confirm_better=1, sound_cooldown_s=600), clock=clock)
    feed(engine, clock, ["poor", "good", "poor"], every=60)  # back to poor after 2 min
    assert outputs.calls.count(("sound", "beep_twice")) == 1
    assert engine.history[-1].sounds_skipped == ("beep_twice",)
    assert engine.history[-1].led == "on"  # the LED still follows the rule


def test_sound_plays_again_after_the_cooldown(outputs, clock):
    engine = RuleEngine(outputs, timing=Timing(confirm_worse=1, confirm_better=1, sound_cooldown_s=600), clock=clock)
    feed(engine, clock, ["poor", "good"], every=300)
    clock.advance(10)
    engine.update("poor")  # 610 s after the first beep
    assert outputs.calls.count(("sound", "beep_twice")) == 2


# --- Rules from configuration -----------------------------------------------------------


def test_rules_load_from_plain_dicts():
    rules = rules_from_config(DEFAULT_RULES_CONFIG)
    assert [r.name for r in rules] == ["poor", "fair", "good", "unknown"]
    assert rules[0] == Rule("poor", level="poor", led="on", on_enter=("beep_twice",))


def test_reason_rule_before_level_rules(outputs, clock):
    config = [{"name": "dark", "reason": "dark_poor", "led": "blink_fast", "on_enter": ["beep_long"]}]
    engine = RuleEngine(outputs, rules=rules_from_config(config + DEFAULT_RULES_CONFIG), clock=clock)
    engine.update("poor", ["dark_poor", "cold_fair"])
    assert engine.active.name == "dark"
    assert outputs.calls == [("led", "blink_fast"), ("sound", "beep_long")]
    engine2 = RuleEngine(RecordingActuators(), rules=engine.rules, clock=clock)
    engine2.update("poor", ["hot_poor"])
    assert engine2.active.name == "poor"


@pytest.mark.parametrize(
    "item",
    [
        {"name": "x"},  # no level and no reason
        {"name": "x", "level": "terrible"},
        {"name": "x", "level": "poor", "led": "rainbow"},
        {"name": "x", "level": "poor", "on_enter": ["siren"]},
    ],
)
def test_invalid_rule_fails_at_load_time(item):
    with pytest.raises(ValueError):
        rules_from_config([item])


def test_no_matching_rule_keeps_the_current_state(outputs, clock):
    engine = RuleEngine(outputs, rules=rules_from_config([{"name": "poor", "level": "poor", "led": "on"}]), clock=clock)
    assert engine.update("good") is None
    assert engine.active is None
    assert outputs.calls == []


# --- Robustness and logging -----------------------------------------------------------------


class BrokenActuators(RecordingActuators):
    def play(self, sound):
        raise OSError("buzzer unplugged")


def test_actuator_error_is_logged_and_does_not_stop_the_engine(clock, caplog):
    outputs = BrokenActuators()
    engine = RuleEngine(outputs, clock=clock)
    with caplog.at_level(logging.ERROR, logger="station.rules"):
        trigger = engine.update("poor")
    assert trigger.rule == "poor"
    assert trigger.sounds_played == ()
    assert ("led", "on") in outputs.calls
    assert "buzzer unplugged" in caplog.text


def test_every_trigger_is_logged(engine, clock, caplog):
    with caplog.at_level(logging.INFO, logger="station.rules"):
        feed(engine, clock, ["good", "poor", "poor"])
    messages = [r.getMessage() for r in caplog.records if r.name == "station.rules"]
    assert len(messages) == 2
    assert messages[1].startswith("rule poor triggered (from good; level=poor")
    assert "LED on, sounds beep_twice" in messages[1]
