"""The API's MQTT connection to the station daemon (docs/architecture.md, flow b).

- ``request_measure(quantity)`` publishes ``nature-guess/v1/{station}/cmd/measure``
  and waits up to 3 s for the matching ``.../reply/measure`` (the daemon of #17
  answers with a sensor reading plus the ``request_id``).
- ``publish_feedback(result)`` publishes ``.../cmd/feedback`` after a guess.
- ``station_state`` is the retained ``.../status`` of the daemon ("online"/"offline").

The connection is made in the background (``connect_async``), so the API starts
even when the broker is down; ``connected`` says whether it is up right now.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from typing import Any, Callable

log = logging.getLogger("api.mqtt")

MEASURE_TIMEOUT_S = 3.0


class NotConnected(RuntimeError):
    """The broker is not reachable right now."""


def _paho_client():
    import paho.mqtt.client as mqtt  # imported here: tests inject a fake client

    return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)


class MqttLink:
    def __init__(
        self,
        host: str,
        port: int,
        station_id: str,
        username: str | None = None,
        password: str | None = None,
        client_factory: Callable[[], Any] = _paho_client,
    ) -> None:
        self.host, self.port = host, port
        self.base = f"nature-guess/v1/{station_id}"
        self.connected = False
        self.station_state: str | None = None
        self._pending: dict[str, tuple[threading.Event, dict]] = {}
        self._lock = threading.Lock()
        self.client = client_factory()
        if username:
            self.client.username_pw_set(username, password)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    # --- lifecycle -----------------------------------------------------------

    def start(self) -> None:
        self.client.connect_async(self.host, self.port, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()

    # --- paho callbacks (run in paho's network thread) ----------------------------

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        if getattr(reason_code, "is_failure", reason_code != 0):
            log.warning("MQTT connection refused: %s", reason_code)
            return
        self.connected = True
        client.subscribe(f"{self.base}/reply/measure", qos=1)
        client.subscribe(f"{self.base}/status", qos=1)
        log.info("MQTT connected to %s:%s", self.host, self.port)

    def _on_disconnect(self, client, userdata, *args) -> None:
        self.connected = False
        log.warning("MQTT disconnected from %s:%s", self.host, self.port)

    def _on_message(self, client, userdata, message) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            log.warning("ignoring invalid JSON on %s", message.topic)
            return
        if message.topic == f"{self.base}/status":
            self.station_state = payload.get("state")
        elif message.topic == f"{self.base}/reply/measure":
            with self._lock:
                waiting = self._pending.get(payload.get("request_id"))
            if waiting:  # a reply nobody waits for any more (timed out) is dropped
                event, box = waiting
                box["reading"] = payload
                event.set()

    # --- requests -----------------------------------------------------------------------

    def request_measure(self, quantity: str, timeout: float = MEASURE_TIMEOUT_S) -> dict | None:
        """A fresh reading from the daemon, or None if it did not answer in time.

        Raises ``NotConnected`` when the broker is not reachable, so the caller
        can choose another source.
        """
        if not self.connected:
            raise NotConnected(f"{self.host}:{self.port}")
        request_id = uuid.uuid4().hex
        event, box = threading.Event(), {}
        with self._lock:
            self._pending[request_id] = (event, box)
        try:
            self.client.publish(f"{self.base}/cmd/measure",
                                json.dumps({"request_id": request_id, "quantity": quantity}), qos=1)
            if not event.wait(timeout):
                log.warning("no reply/measure for %s within %.1f s", quantity, timeout)
                return None
            return box["reading"]
        finally:
            with self._lock:
                self._pending.pop(request_id, None)

    def publish_feedback(self, result: str) -> None:
        """Tell the station how the round went (whisperer, hit, miss, void).

        The daemon shows it on the LED and the buzzer (station/rules/feedback.py, #35).
        Nobody has to listen: with the station off the round counts all the same.
        """
        if self.connected:
            self.client.publish(f"{self.base}/cmd/feedback", json.dumps({"result": result}), qos=1)
