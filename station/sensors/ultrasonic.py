"""Grove Ultrasonic Ranger on port D16 (#9).

The ranger shares one SIG pin for trigger and echo, which makes the timing the
least reliable part of the station. We take several samples and use the median,
dropping timeouts and values outside the module's 2-400 cm range. If too few
samples survive, the Reading is marked invalid instead of publishing an outlier.
"""

from __future__ import annotations

import time
from typing import Any, Callable

from .base import Reading, median

MIN_CM = 2.0
MAX_CM = 400.0
# Round-trip time for 1 cm at ~343 m/s is about 58 us. gpiozero does the timing
# for us; this helper documents the conversion and is used by the unit tests.
US_PER_CM = 58.0


def echo_us_to_cm(echo_us: float) -> float:
    if echo_us <= 0:
        raise ValueError("echo pulse length must be positive")
    return echo_us / US_PER_CM


class UltrasonicSensor:
    """Report distance in centimetres using the Grove single-pin ranger."""

    name = "ultrasonic"
    fields = ("distance",)
    min_interval_s = 0.1

    def __init__(
        self,
        pin: int = 16,
        samples: int = 5,
        ranger_factory: Callable[[int], Any] | None = None,
    ) -> None:
        self.pin = pin
        self.samples = samples
        self._owns_ranger = ranger_factory is None
        self._ranger = ranger_factory(pin) if ranger_factory else self._open_ranger(pin)

    @staticmethod
    def _open_ranger(pin: int) -> Any:
        # Lazy import so this module is importable on a dev machine.
        from gpiozero import DistanceSensor

        # The Grove Ranger uses one pin for both trigger and echo.
        return DistanceSensor(echo=pin, trigger=pin, max_distance=4.0)

    def read(self) -> Reading:
        values: list[float] = []
        errors: list[str] = []
        for _ in range(self.samples):
            try:
                metres = self._ranger.distance
            except Exception as exc:  # noqa: BLE001 - timeouts are expected
                errors.append(str(exc))
            else:
                if metres is None:
                    errors.append("empty reading")
                else:
                    centimetres = float(metres) * 100
                    if MIN_CM <= centimetres <= MAX_CM:
                        values.append(round(centimetres, 1))
                    else:
                        errors.append(f"out of range: {centimetres:.1f} cm")
            # Give the module time to settle between triggers.
            time.sleep(0.02)

        if len(values) < max(1, self.samples // 2):
            detail = errors[-1] if errors else "no samples"
            return Reading(
                sensor=self.name,
                fields={"distance": 0.0},
                valid=False,
                error=f"too few valid distance samples ({len(values)}/{self.samples}): {detail}",
                raw={"samples": float(len(values))},
            )

        return Reading(
            sensor=self.name,
            fields={"distance": median(values)},
            raw={"samples": float(len(values)), "rejected": float(len(errors))},
        )

    def close(self) -> None:
        if self._owns_ranger:
            self._ranger.close()
