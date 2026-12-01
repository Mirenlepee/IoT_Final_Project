"""Where the real value of a guess comes from (#27).

docs/api-contract.md, ``POST /api/sessions/{id}/guesses`` step 3: the API asks
the station daemon for a fresh reading over MQTT **when the guess arrives**. If
it does not answer in 3 s, or the value for that quantity is not ``ok``, the
round is void.

``MqttMeasurer`` does that. When the broker itself is not reachable (a laptop
without Docker running), it falls back to the newest InfluxDB reading if it is
at most ``GAME_MAX_READING_AGE_S`` old, so the game can still be played in
development; on the station the broker is local and always up.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from app.mqtt_link import MqttLink, NotConnected
from app.readings_store import ReadingsStore, ReadingsUnavailable
from game import Question

log = logging.getLogger("api.measure")


@dataclass(frozen=True)
class Measurement:
    value: float
    ts: datetime


class Measurer(Protocol):
    def measure(self, question: Question) -> Measurement | None:
        """The real value for this question now, or None if the station cannot
        measure it (the round is then void, as the game design says)."""
        ...


def _parse_ts(text: str | None) -> datetime:
    if not text:
        return datetime.now(timezone.utc)
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class ReadingsMeasurer:
    """Newest reading from InfluxDB, if it is at most ``max_age`` old."""

    def __init__(self, readings: ReadingsStore, station: str, max_age: timedelta, clock=None) -> None:
        self.readings = readings
        self.station = station
        self.max_age = max_age
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def measure(self, question: Question) -> Measurement | None:
        try:
            latest = self.readings.latest(self.station, self.clock() - self.max_age)
        except ReadingsUnavailable:
            log.warning("cannot measure %s: InfluxDB unavailable", question.value)
            return None
        value = latest.get(question.quantity.value)
        return Measurement(value.value, value.ts) if value else None


class MqttMeasurer:
    """Fresh measurement from the daemon over MQTT (the contract's way)."""

    def __init__(self, link: MqttLink, fallback: Measurer | None = None) -> None:
        self.link = link
        self.fallback = fallback

    def measure(self, question: Question) -> Measurement | None:
        quantity = question.quantity.value
        try:
            reading = self.link.request_measure(quantity)
        except NotConnected:
            if self.fallback is None:
                return None
            log.warning("MQTT broker unreachable: %s taken from the newest InfluxDB reading", quantity)
            return self.fallback.measure(question)
        if reading is None:  # the daemon did not answer in time
            return None
        if reading.get("status", {}).get(quantity) != "ok":
            return None
        value = reading.get("values", {}).get(quantity)
        return Measurement(float(value), _parse_ts(reading.get("ts"))) if value is not None else None
