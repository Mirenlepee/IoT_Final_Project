"""Deterministic simulated sensors for development, CI and demos.

The simulation is deliberately simple: seeded pseudo-random values inside the
same ranges the real Grove modules report. Seeding per sensor kind means a demo
is reproducible and a test can assert exact values without hardware.
"""

from __future__ import annotations

import random
from typing import Mapping

from .base import Reading, SENSOR_KINDS

DEFAULT_RANGES: Mapping[str, Mapping[str, tuple[float, float]]] = {
    "light": {"light": (60.0, 2000.0)},
    "temperature_humidity": {
        "temperature": (15.0, 25.0),
        "humidity": (40.0, 80.0),
    },
    "ultrasonic": {"distance": (50.0, 300.0)},
}

# Small scenario switches make the demo more convincing than flat noise.
SCENARIO_RANGES: Mapping[str, Mapping[str, tuple[float, float]]] = {
    "night": {"light": (0.0, 5.0)},
    "rain": {"humidity": (85.0, 100.0), "light": (30.0, 300.0)},
}


class SimulatedSensor:
    """Stand-in for a hardware sensor, producing valid Readings in a known range."""

    min_interval_s = 0.0

    def __init__(
        self,
        kind: str,
        seed: int = 1337,
        scenario: str = "day",
    ) -> None:
        if kind not in SENSOR_KINDS:
            raise ValueError(f"unknown sensor kind: {kind!r}")

        ranges: dict[str, tuple[float, float]] = dict(DEFAULT_RANGES[kind])
        ranges.update(SCENARIO_RANGES.get(scenario, {}))
        self.kind = kind
        self.scenario = scenario
        self.name = kind
        self.fields = tuple(ranges)
        self.ranges = ranges
        self._rng = random.Random(f"{seed}:{kind}:{scenario}")

    def read(self) -> Reading:
        values = {
            name: round(self._rng.uniform(low, high), 1)
            for name, (low, high) in self.ranges.items()
        }
        return Reading(sensor=self.name, fields=values, raw=dict(values))

    def close(self) -> None:
        """No resources to release."""
