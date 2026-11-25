"""Station sensors with a swappable simulated mode.

``build_all()`` is the single entry point used by the CLI, the tests and — in
#17 — the sampling daemon. Hardware drivers are imported only when they are
actually needed, so importing this package never requires Pi libraries.
"""

from __future__ import annotations

import logging

from .base import (
    SENSOR_KINDS,
    Reading,
    Sensor,
    StationConfig,
    in_range,
    is_raspberry_pi,
    median,
)
from .base_hat_adc import BaseHatADC
from .simulated import SimulatedSensor

logger = logging.getLogger(__name__)

__all__ = [
    "BaseHatADC",
    "Reading",
    "Sensor",
    "SimulatedSensor",
    "StationConfig",
    "build_all",
    "build_sensor",
    "in_range",
    "median",
]


def _build_hardware(kind: str, config: StationConfig) -> Sensor:
    if kind == "light":
        from .light import LightSensor

        return LightSensor(
            channel=config.light_channel,
            calibration_path=config.light_calibration_path,
        )
    if kind == "temperature_humidity":
        from .temperature_humidity import TemperatureHumiditySensor

        return TemperatureHumiditySensor(pin=config.dht_pin)
    if kind == "ultrasonic":
        from .ultrasonic import UltrasonicSensor

        return UltrasonicSensor(pin=config.ultrasonic_pin)
    raise ValueError(f"unknown sensor kind: {kind!r}")


def build_sensor(kind: str, config: StationConfig | None = None) -> Sensor:
    """Return one sensor for ``kind``, honouring ``config.mode``.

    ``auto`` uses hardware on a Pi, simulated elsewhere, and falls back to
    simulated on a Pi if a driver or device is unavailable. ``hardware`` never
    falls back — it is the mode used to verify real wiring in the PR.
    """
    config = config or StationConfig()
    if kind not in SENSOR_KINDS:
        raise ValueError(f"unknown sensor kind: {kind!r}")

    if config.mode == "simulated" or (config.mode == "auto" and not is_raspberry_pi()):
        return SimulatedSensor(kind, seed=config.seed)

    try:
        return _build_hardware(kind, config)
    except Exception as exc:  # noqa: BLE001 - fallback is the whole point
        if config.mode == "hardware":
            raise
        logger.warning("%s unavailable (%s); using simulated sensor", kind, exc)
        return SimulatedSensor(kind, seed=config.seed)


def build_all(config: StationConfig | None = None) -> dict[str, Sensor]:
    """Build every sensor in ``SENSOR_KINDS``."""
    config = config or StationConfig()
    return {kind: build_sensor(kind, config) for kind in SENSOR_KINDS}
