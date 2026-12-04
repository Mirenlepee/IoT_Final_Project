"""The API's MQTT link and measurers (#27), with a fake paho client (no network)."""

import json
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.measure import Measurement, MqttMeasurer, ReadingsMeasurer
from app.mqtt_link import MqttLink, NotConnected
from app.readings_store import LatestValue, ReadingsUnavailable
from game import Question

BASE = "nature-guess/v1/station-01"
NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


class FakeClient:
    """Records what the link publishes; `reply` plays the daemon's answer."""

    def __init__(self):
        self.published = []
        self.subscribed = []
        self.reply = None  # function(command dict) -> reading dict, or None for silence

    def username_pw_set(self, *args):
        pass

    def subscribe(self, topic, qos=0):
        self.subscribed.append(topic)

    def publish(self, topic, payload, qos=0):
        self.published.append((topic, json.loads(payload)))
        if topic.endswith("/cmd/measure") and self.reply:
            answer = self.reply(json.loads(payload))
            if answer is not None:
                # The daemon answers from another thread, like paho's network loop.
                message = SimpleNamespace(topic=f"{BASE}/reply/measure", payload=json.dumps(answer).encode())
                threading.Timer(0.01, self.on_message, (self, None, message)).start()


def make_link(connected=True):
    client = FakeClient()
    link = MqttLink("broker", 1883, "station-01", client_factory=lambda: client)
    if connected:
        link._on_connect(client, None, {}, 0)
    return link, client


def daemon_reply(value, status="ok", quantity="temperature"):
    def reply(command):
        values = {q: None for q in ("temperature", "humidity", "light", "distance")}
        states = {q: "unavailable" for q in values}
        values[quantity], states[quantity] = (value if status == "ok" else None), status
        return {"v": 1, "station_id": "station-01", "spot_id": "dona-casilda", "ts": "2026-12-01T10:00:00.000Z",
                "seq": 1, "simulated": True, "values": values, "status": states,
                "request_id": command["request_id"]}
    return reply


# --- MqttLink -----------------------------------------------------------------------------


def test_link_subscribes_to_replies_and_status_on_connect():
    _, client = make_link()
    assert client.subscribed == [f"{BASE}/reply/measure", f"{BASE}/status"]


def test_request_measure_round_trip():
    link, client = make_link()
    client.reply = daemon_reply(18.4)
    reading = link.request_measure("temperature", timeout=1)
    topic, command = client.published[0]
    assert topic == f"{BASE}/cmd/measure" and command["quantity"] == "temperature"
    assert reading["values"]["temperature"] == 18.4 and reading["request_id"] == command["request_id"]


def test_silent_daemon_gives_none_after_the_timeout():
    link, _ = make_link()
    assert link.request_measure("temperature", timeout=0.05) is None


def test_a_reply_for_another_request_is_ignored():
    link, client = make_link()
    client.reply = lambda command: {**daemon_reply(1.0)(command), "request_id": "someone-else"}
    assert link.request_measure("temperature", timeout=0.1) is None


def test_not_connected_raises():
    link, _ = make_link(connected=False)
    with pytest.raises(NotConnected):
        link.request_measure("light")


def test_status_and_disconnect_are_tracked():
    link, client = make_link()
    link._on_message(client, None, SimpleNamespace(topic=f"{BASE}/status", payload=b'{"state": "online"}'))
    assert link.station_state == "online"
    link._on_disconnect(client, None, None, 0)
    assert link.connected is False


def test_feedback_is_published_only_when_connected():
    link, client = make_link()
    link.publish_feedback("whisperer")
    assert client.published == [(f"{BASE}/cmd/feedback", {"result": "whisperer"})]
    offline, offline_client = make_link(connected=False)
    offline.publish_feedback("hit")
    assert offline_client.published == []


# --- MqttMeasurer and ReadingsMeasurer ---------------------------------------------------------------


class FakeReadings:
    def __init__(self, latest=None, fail=False):
        self._latest, self.fail = latest or {}, fail

    def latest(self, station, since):
        if self.fail:
            raise ReadingsUnavailable("down")
        return {k: v for k, v in self._latest.items() if v.ts >= since}

    def history(self, *args):
        return []

    def daily(self, *args):
        return []


def readings_measurer(**kwargs):
    return ReadingsMeasurer(FakeReadings(**kwargs), "station-01", timedelta(seconds=60), clock=lambda: NOW)


def test_mqtt_measurer_returns_the_daemon_value():
    link, client = make_link()
    client.reply = daemon_reply(64.0, quantity="humidity")
    assert MqttMeasurer(link).measure(Question.HUMIDITY) == Measurement(64.0, NOW)


def test_distance_questions_ask_for_distance():
    link, client = make_link()
    client.reply = daemon_reply(52.0, quantity="distance")
    assert MqttMeasurer(link).measure(Question.DISTANCE_YOU).value == 52.0
    assert client.published[0][1]["quantity"] == "distance"


@pytest.mark.parametrize("status", ["out_of_range", "error", "unavailable"])
def test_a_sensor_that_is_not_ok_makes_a_void_round(status):
    link, client = make_link()
    client.reply = daemon_reply(None, status=status)
    assert MqttMeasurer(link).measure(Question.TEMPERATURE) is None


def test_broker_down_falls_back_to_a_fresh_influxdb_reading():
    link, _ = make_link(connected=False)
    fresh = {"light": LatestValue("light", 900.0, NOW - timedelta(seconds=20), "dona-casilda", True)}
    assert MqttMeasurer(link, readings_measurer(latest=fresh)).measure(Question.LIGHT).value == 900.0


def test_old_influxdb_reading_is_not_used():
    old = {"light": LatestValue("light", 900.0, NOW - timedelta(minutes=5), "dona-casilda", True)}
    assert readings_measurer(latest=old).measure(Question.LIGHT) is None


def test_influxdb_down_gives_none():
    assert readings_measurer(fail=True).measure(Question.LIGHT) is None
