"""Game feedback on the station (#35): the LED and the buzzer react to the player's round."""

import json
import logging
import sys
import types

import pytest

from station.daemon.mqtt_daemon import DaemonConfig, StationDaemon
from station.rules import (
    LED_MODES,
    PATTERNS,
    SOUNDS,
    GameFeedback,
    RecordingActuators,
    RuleEngine,
    Timing,
)
from station.sensors import Reading, StationConfig


class FakeTimer:
    """Stands in for threading.Timer: the test decides when it fires."""

    def __init__(self, interval, function, args=()):
        self.interval, self.function, self.args = interval, function, args
        self.started = self.cancelled = False
        self.daemon = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        """What the clock would do after ``interval`` seconds, unless it was cancelled."""
        if self.started and not self.cancelled:
            self.function(*self.args)


def timer_factory(timers):
    """A ``timer_factory`` for GameFeedback that records the timers instead of starting threads."""
    def factory(interval, function, args=()):
        timer = FakeTimer(interval, function, args)
        timers.append(timer)
        return timer

    return factory


@pytest.fixture
def timers():
    return []


@pytest.fixture
def outputs():
    return RecordingActuators()


@pytest.fixture
def engine(outputs):
    return RuleEngine(outputs, timing=Timing(confirm_worse=2, confirm_better=3))


@pytest.fixture
def feedback(engine, timers):
    return GameFeedback(engine, hold_s=3.0, timer_factory=timer_factory(timers))


# --- the patterns ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("result", "calls"),
    [
        ("whisperer", [("led", "blink_fast"), ("sound", "beep_thrice")]),
        ("hit", [("led", "on"), ("sound", "beep_once")]),
        ("miss", [("led", "blink_slow")]),
    ],
)
def test_each_result_shows_its_own_pattern(feedback, outputs, result, calls):
    assert feedback.handle(result) is True
    assert outputs.calls == calls


def test_every_pattern_uses_outputs_that_exist():
    for pattern in PATTERNS.values():
        assert pattern.led in LED_MODES
        assert pattern.sound is None or pattern.sound in SOUNDS


def test_the_three_patterns_can_be_told_apart():
    assert len({(p.led, p.sound) for p in PATTERNS.values()}) == 3


@pytest.mark.parametrize("result", ["void", "unknown-result", "", None])
def test_a_void_round_and_unknown_results_show_nothing(feedback, outputs, timers, result):
    assert feedback.handle(result) is False
    assert outputs.calls == []
    assert timers == []


def test_an_unknown_result_is_logged(feedback, caplog):
    with caplog.at_level(logging.WARNING, logger="station.rules.feedback"):
        feedback.handle("applause")
    assert "applause" in caplog.text


def test_the_hold_time_must_be_positive(engine):
    with pytest.raises(ValueError):
        GameFeedback(engine, hold_s=0)


# --- priority over the conditions -------------------------------------------------------


def test_the_conditions_are_ignored_while_the_feedback_is_shown(feedback, engine, outputs):
    engine.update("good")
    feedback.handle("hit")
    shown = list(outputs.calls)

    assert engine.update("poor") is None
    assert engine.update("poor") is None  # two in a row would switch the rule
    assert outputs.calls == shown


def test_the_led_goes_back_to_the_conditions_when_the_time_is_up(feedback, engine, outputs, timers):
    engine.update("poor")                      # LED on, two beeps
    feedback.handle("whisperer")
    assert timers[-1].interval == 3.0 and timers[-1].started and timers[-1].daemon

    outputs.calls.clear()
    timers[-1].fire()

    assert outputs.calls == [("led", "on")]    # what the "poor" rule says
    engine.update("good"), engine.update("good"), engine.update("good")
    assert outputs.calls[-1] == ("led", "off")  # the rules work again


def test_a_fair_station_goes_back_to_blinking_slowly(feedback, engine, outputs, timers):
    engine.update("fair")
    feedback.handle("miss")
    outputs.calls.clear()
    timers[-1].fire()
    assert outputs.calls == [("led", "blink_slow")]


def test_before_the_first_reading_there_is_nothing_to_go_back_to(feedback, outputs, timers):
    feedback.handle("hit")
    outputs.calls.clear()
    timers[-1].fire()
    assert outputs.calls == []


def test_verdicts_counted_before_the_feedback_do_not_count_after_it(feedback, engine, outputs, timers):
    engine.update("good")
    engine.update("poor")                       # 1 of 2 needed
    feedback.handle("hit")
    timers[-1].fire()
    outputs.calls.clear()

    engine.update("poor")                       # starts again at 1 of 2: no change yet
    assert outputs.calls == []
    engine.update("poor")
    assert ("led", "on") in outputs.calls


# --- several results in a row -------------------------------------------------------------


def test_a_new_result_replaces_the_one_being_shown(feedback, outputs, timers):
    feedback.handle("hit")
    first = timers[-1]
    feedback.handle("whisperer")
    second = timers[-1]

    assert first.cancelled and not second.cancelled
    assert outputs.calls[-2:] == [("led", "blink_fast"), ("sound", "beep_thrice")]


def test_the_old_timer_cannot_end_the_new_pattern(feedback, engine, outputs, timers):
    engine.update("good")
    feedback.handle("hit")
    first = timers[-1]
    feedback.handle("miss")
    outputs.calls.clear()

    # The old timer had already started its callback when the new result arrived.
    first.function(*first.args)
    assert outputs.calls == []                  # the miss pattern is still on

    timers[-1].fire()
    assert outputs.calls == [("led", "off")]    # now it is over


def test_idle_ends_the_feedback_at_once(feedback, engine, outputs, timers):
    engine.update("poor")
    feedback.handle("hit")
    outputs.calls.clear()

    assert feedback.handle("idle") is False
    assert timers[-1].cancelled
    assert outputs.calls == [("led", "on")]


def test_idle_with_nothing_shown_does_nothing(feedback, outputs):
    feedback.handle("idle")
    assert outputs.calls == []


def test_close_cancels_the_pending_return(feedback, timers):
    feedback.handle("hit")
    feedback.close()
    assert timers[-1].cancelled


# --- the hardware may fail ----------------------------------------------------------------


class BrokenBuzzer(RecordingActuators):
    def play(self, sound):
        raise RuntimeError("buzzer unplugged")


def test_a_broken_buzzer_does_not_stop_the_feedback(timers):
    outputs = BrokenBuzzer()
    engine = RuleEngine(outputs)
    feedback = GameFeedback(engine, timer_factory=timer_factory(timers))

    assert feedback.handle("hit") is True       # no exception
    assert ("led", "on") in outputs.calls
    assert timers[-1].started


def test_the_engine_refuses_outputs_that_do_not_exist(engine):
    with pytest.raises(ValueError):
        engine.override("purple")
    with pytest.raises(ValueError):
        engine.override("on", "fanfare")


# --- inside the daemon ----------------------------------------------------------------------


class ConstantSensor:
    def __init__(self, name, **fields):
        self.name, self.fields, self.values = name, tuple(fields), fields

    def read(self):
        return Reading(sensor=self.name, fields=dict(self.values), valid=True)

    def close(self):
        return None


def make_daemon(rules="default", **config):
    sensors = {
        "light": ConstantSensor("light", light=20000.0),
        "temperature_humidity": ConstantSensor("temperature_humidity", temperature=18.0, humidity=60.0),
        "ultrasonic": ConstantSensor("ultrasonic", distance=150.0),
    }
    daemon_config = DaemonConfig(sample_count=1, sensor=StationConfig(mode="simulated"), **config)
    if rules == "default":
        return StationDaemon(daemon_config, sensors=sensors)
    return StationDaemon(daemon_config, sensors=sensors, rules=rules)


@pytest.fixture
def daemon():
    daemon = make_daemon()
    yield daemon
    daemon.close()            # cancels the real timer of the feedback


def outputs_of(daemon):
    return daemon.rules.engine.actuators


def test_the_daemon_shows_the_feedback_of_a_message(daemon):
    daemon.handle_feedback(json.dumps({"result": "whisperer"}).encode())
    assert outputs_of(daemon).calls == [("led", "blink_fast"), ("sound", "beep_thrice")]


@pytest.mark.parametrize("payload", [b"not json", b"{}", b'{"result": 3}', b'["hit"]', b'"hit"', b""])
def test_a_bad_message_is_logged_and_ignored(daemon, payload, caplog):
    with caplog.at_level(logging.WARNING):
        daemon.handle_feedback(payload)
    assert outputs_of(daemon).calls == []
    assert "feedback" in caplog.text.lower()


def test_feedback_can_be_turned_off_from_the_environment():
    assert DaemonConfig.from_env({}).feedback_enabled is True
    assert DaemonConfig.from_env({"STATION_FEEDBACK": "0"}).feedback_enabled is False
    assert DaemonConfig.from_env({"STATION_FEEDBACK": "off"}).feedback_enabled is False


def test_the_hold_time_comes_from_the_environment():
    assert DaemonConfig.from_env({}).feedback_hold_s == 3.0
    assert DaemonConfig.from_env({"STATION_FEEDBACK_SECONDS": "1.5"}).feedback_hold_s == 1.5
    with pytest.raises(ValueError):
        DaemonConfig.from_env({"STATION_FEEDBACK_SECONDS": "0"})


def test_a_daemon_with_feedback_off_ignores_the_messages():
    daemon = make_daemon(feedback_enabled=False)
    daemon.handle_feedback(b'{"result": "hit"}')
    assert outputs_of(daemon).calls == []
    assert daemon.listens_to_feedback is False
    daemon.close()


def test_without_the_rules_there_is_no_feedback_either():
    daemon = make_daemon(rules_enabled=False)
    daemon.handle_feedback(b'{"result": "hit"}')           # no LED to drive: nothing happens
    assert daemon.listens_to_feedback is False
    daemon.close()


def test_the_feedback_hold_time_reaches_the_rules():
    daemon = make_daemon(feedback_hold_s=7.0)
    assert daemon.rules.feedback.hold_s == 7.0
    daemon.close()


def test_the_telemetry_does_not_change_the_led_while_the_feedback_is_shown(daemon):
    daemon.apply_rules(daemon.build_reading())              # daylight: good
    daemon.handle_feedback(b'{"result": "hit"}')
    shown = list(outputs_of(daemon).calls)

    daemon.sensors["light"].values["light"] = 30.0           # sensor covered: poor
    for _ in range(3):
        daemon.apply_rules(daemon.build_reading())

    assert outputs_of(daemon).calls == shown


# --- the MQTT side: subscription and dispatch -------------------------------------------------


class FakeClient:
    """Just enough of paho's client to run StationDaemon.run() once and play its callbacks."""

    instance = None

    def __init__(self, *args):
        FakeClient.instance = self
        self.subscribed, self.published = [], []
        self.on_connect = self.on_message = None

    def will_set(self, *args, **kwargs): pass
    def username_pw_set(self, *args): pass
    def connect(self, *args, **kwargs): pass
    def loop_start(self): pass
    def loop_stop(self): pass
    def disconnect(self): pass

    def subscribe(self, topic, qos=0):
        self.subscribed.append(topic)

    def publish(self, topic, payload, qos=0, retain=False):
        self.published.append((topic, json.loads(payload)))


def run_with_fake_mqtt(daemon, monkeypatch):
    """Run the daemon until its (already set) stop flag, and return the fake client."""
    client_module = types.ModuleType("paho.mqtt.client")
    client_module.Client = FakeClient
    client_module.CallbackAPIVersion = types.SimpleNamespace(VERSION2=2)
    mqtt_module = types.ModuleType("paho.mqtt")
    mqtt_module.client = client_module
    paho_module = types.ModuleType("paho")
    paho_module.mqtt = mqtt_module
    for name, module in (("paho", paho_module), ("paho.mqtt", mqtt_module), ("paho.mqtt.client", client_module)):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr("signal.signal", lambda *args: None)   # do not touch pytest's handlers

    daemon._stop.set()
    daemon.run()
    return FakeClient.instance


def message(topic, payload):
    return types.SimpleNamespace(topic=topic, payload=payload)


def test_the_daemon_subscribes_to_the_feedback_topic(monkeypatch):
    daemon = make_daemon()
    client = run_with_fake_mqtt(daemon, monkeypatch)
    client.on_connect(client, None, {}, 0, None)

    assert "nature-guess/v1/station-01/cmd/measure" in client.subscribed
    assert "nature-guess/v1/station-01/cmd/feedback" in client.subscribed


def test_the_daemon_does_not_subscribe_when_feedback_is_off(monkeypatch):
    daemon = make_daemon(feedback_enabled=False)
    client = run_with_fake_mqtt(daemon, monkeypatch)
    client.on_connect(client, None, {}, 0, None)

    assert client.subscribed == ["nature-guess/v1/station-01/cmd/measure"]


def test_a_feedback_message_reaches_the_leds_and_is_not_taken_for_a_measure_request(monkeypatch):
    daemon = make_daemon()
    client = run_with_fake_mqtt(daemon, monkeypatch)
    published_before = len(client.published)

    client.on_message(client, None, message("nature-guess/v1/station-01/cmd/feedback", b'{"result": "hit"}'))

    assert outputs_of(daemon).calls == [("led", "on"), ("sound", "beep_once")]
    assert len(client.published) == published_before        # no reply/measure was sent
    daemon.close()


def test_a_measure_request_still_gets_its_reply(monkeypatch):
    daemon = make_daemon()
    client = run_with_fake_mqtt(daemon, monkeypatch)

    payload = json.dumps({"request_id": "abc", "quantity": "light"}).encode()
    client.on_message(client, None, message("nature-guess/v1/station-01/cmd/measure", payload))

    topic, reply = client.published[-1]
    assert topic.endswith("/reply/measure") and reply["request_id"] == "abc"
    assert reply["values"]["light"] == 20000.0
    daemon.close()
