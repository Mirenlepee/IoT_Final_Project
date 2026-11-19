"""Shared types, configuration and validation helpers for station sensors.

Hardware libraries are imported lazily by the concrete sensor modules, so this
package can be imported on a developer machine or in CI without lgpio, smbus2
or adafruit_dht being installed.
"""

from __future__ import annotations

import os
import platform
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

SENSOR_KINDS = ("light", "temperature_humidity", "ultrasonic")


@dataclass(frozen=True)
class Reading:
    """One sample from a sensor, valid or explicitly invalid.

    ``fields`` uses the names of the InfluxDB fields the dashboards query
    (``light``, ``temperature``, ``humidity``, ``distance``), so a Reading can be
    published without renaming anything later in the daemon (#17). ``raw``
    keeps the uncalibrated value for debugging and calibration.
    """

    sensor: str
    fields: Mapping[str, float]
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    valid: bool = True
    error: str | None = None
    raw: Mapping[str, float] = field(default_factory=dict)
    calibrated: bool = True

    def __post_init__(self) -> None:
        if not self.sensor:
            raise ValueError("a reading needs a sensor name")
        if not self.fields:
            raise ValueError("a reading needs at least one field")
        if not self.valid and not self.error:
            raise ValueError("an invalid reading needs an error message")

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly representation for ``read_sensors.py --json``."""
        return {
            "sensor": self.sensor,
            "timestamp": self.timestamp.isoformat(),
            "fields": dict(self.fields),
            "raw": dict(self.raw),
            "valid": self.valid,
            "error": self.error,
            "calibrated": self.calibrated,
        }


@runtime_checkable
class Sensor(Protocol):
    """The tiny interface every hardware and simulated sensor implements."""

    name: str
    fields: tuple[str, ...]
    min_interval_s: float

    def read(self) -> Reading:
        """Take one sample. Never raises: failures are returned as invalid Readings."""

    def close(self) -> None:
        """Release any hardware resources."""


@dataclass(frozen=True)
class StationConfig:
    """Runtime knobs, with defaults that match ``docs/hardware.md``."""

    mode: str = "auto"  # auto | hardware | simulated
    light_channel: int = 0  # A0
    dht_pin: int = 22  # D22
    ultrasonic_pin: int = 16  # D16
    sample_interval_s: float = 10.0
    seed: int = 1337  # only used by simulated sensors
    light_calibration_path: Path = field(
        default_factory=lambda: Path(__file__).with_name("calibration") / "light.json"
    )

    def __post_init__(self) -> None:
        if self.mode not in ("auto", "hardware", "simulated"):
            raise ValueError(f"unknown sensor mode: {self.mode!r}")
        if self.sample_interval_s <= 0:
            raise ValueError("sample_interval_s must be positive")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> StationConfig:
        """Build a config from environment variables (documented in .env.example)."""
        env: Mapping[str, str] = os.environ if environ is None else environ
        default_path = cls().light_calibration_path
        return cls(
            mode=env.get("STATION_SENSOR_MODE", "auto").strip().lower(),
            light_channel=int(env.get("STATION_LIGHT_ADC_CHANNEL", "0")),
            dht_pin=int(env.get("STATION_DHT_GPIO", "22")),
            ultrasonic_pin=int(env.get("STATION_ULTRASONIC_GPIO", "16")),
            sample_interval_s=float(env.get("STATION_SAMPLE_INTERVAL_S", "10")),
            seed=int(env.get("STATION_SIM_SEED", "1337")),
            light_calibration_path=Path(
                env.get("STATION_LIGHT_CALIBRATION", str(default_path))
            ),
        )


def is_raspberry_pi() -> bool:
    """Best-effort detection used by ``mode=auto``."""
    return platform.machine() == "aarch64" or Path("/proc/device-tree/model").exists()


def in_range(value: float, low: float, high: float) -> bool:
    """Inclusive range check used by every sensor's validation."""
    return low <= value <= high


def median(values: Sequence[float]) -> float:
    return statistics.median(values)
