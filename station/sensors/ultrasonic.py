"""Grove Ultrasonic Ranger on port D16 (#9).

The ranger shares one SIG pin for trigger and echo, which makes the timing the
least reliable part of the station. We take several samples and use the median,
dropping timeouts and values outside the module's 2-400 cm range. If too few
samples survive, the Reading is marked invalid instead of publishing an outlier.

gpiozero's ``DistanceSensor`` cannot drive this module: it is for rangers with
two pins and refuses the same pin twice (``GPIOPinInUse``). ``GroveRanger``
runs the one-pin protocol on top of gpiozero's pin.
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
# How long to wait for the echo to begin, and for it to end. 400 cm is about
# 23 ms of echo; a longer one means there is nothing in range.
ECHO_START_TIMEOUT_NS = 10_000_000
ECHO_TIMEOUT_NS = 30_000_000


def echo_us_to_cm(echo_us: float) -> float:
    if echo_us <= 0:
        raise ValueError("echo pulse length must be positive")
    return echo_us / US_PER_CM


class GroveRanger:
    """The Grove Ultrasonic Ranger on one GPIO pin.

    One measurement: drive SIG high for at least 10 us, release the pin, and
    time the high pulse the module answers with. The tests pass their own
    ``device`` (anything with ``pin`` and ``close``) and ``clock_ns``.
    """

    def __init__(
        self,
        pin: int,
        device: Any = None,
        clock_ns: Callable[[], int] = time.perf_counter_ns,
    ) -> None:
        if device is None:
            from gpiozero import GPIODevice  # lazy: importable without gpiozero

            device = GPIODevice(pin)  # reserves the pin
        self._device = device
        self._clock_ns = clock_ns

    @property
    def distance(self) -> float:
        """Distance in metres. Raises ``TimeoutError`` if there is no echo."""
        pin = self._device.pin
        pin.function = "output"
        pin.state = False
        time.sleep(2e-6)
        pin.state = True
        time.sleep(10e-6)
        pin.state = False
        pin.function = "input"

        started = self._wait_while(pin, False, ECHO_START_TIMEOUT_NS, "no echo from the ranger")
        ended = self._wait_while(pin, True, ECHO_TIMEOUT_NS, "echo too long: nothing in range")
        return echo_us_to_cm((ended - started) / 1000) / 100

    def _wait_while(self, pin: Any, level: bool, timeout_ns: int, message: str) -> int:
        """Poll until the line leaves ``level``; returns the time it did."""
        deadline = self._clock_ns() + timeout_ns
        while bool(pin.state) == level:
            if self._clock_ns() > deadline:
                raise TimeoutError(message)
        return self._clock_ns()

    def close(self) -> None:
        self._device.close()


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
        return GroveRanger(pin)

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
