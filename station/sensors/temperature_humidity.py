"""Grove Temperature & Humidity Sensor v1.2 on port D22 (#8).

The DHT11 family is single-wire digital and needs microsecond timing that Linux
does not guarantee, so a share of reads fails. That is handled here: retries
with a short backoff, and a Reading with ``valid=False`` instead of an exception
when all attempts fail. The driver used is adafruit_dht with pulseio disabled,
the only combination that works on a Pi 5 (see the setup guide, section 7).
"""

from __future__ import annotations

import time
from typing import Any, Callable

from .base import Reading, in_range

TEMP_RANGE = (-40.0, 80.0)
HUMIDITY_RANGE = (0.0, 100.0)
# Values outside the DHT11's own envelope are suspicious even if physically
# representable; report them so the daemon can discard them.
DHT11_TEMP_RANGE = (0.0, 50.0)
DHT11_HUMIDITY_RANGE = (20.0, 90.0)


class TemperatureHumiditySensor:
    """Read temperature in Celsius and relative humidity in percent."""

    name = "temperature_humidity"
    fields = ("temperature", "humidity")
    min_interval_s = 2.0  # DHT11 needs at least 1-2 s between conversions

    def __init__(
        self,
        pin: int = 22,
        retries: int = 3,
        retry_delay_s: float = 1.0,
        sensor_factory: Callable[[int], Any] | None = None,
    ) -> None:
        self.pin = pin
        self.retries = retries
        self.retry_delay_s = retry_delay_s
        self._owns_sensor = sensor_factory is None
        self._sensor = sensor_factory(pin) if sensor_factory else self._open_dht(pin)

    @staticmethod
    def _open_dht(pin: int) -> Any:
        # Imported lazily: these libraries are not available on a dev machine.
        import adafruit_dht
        import board

        board_pin = getattr(board, f"D{pin}")
        return adafruit_dht.DHT11(board_pin, use_pulseio=False)

    def read(self) -> Reading:
        last_error = "no reading attempted"
        for attempt in range(1, self.retries + 1):
            try:
                temperature = self._sensor.temperature
                humidity = self._sensor.humidity
            except RuntimeError as exc:
                # adafruit_dht raises RuntimeError for a failed pulse; retrying
                # is expected behaviour, not a hardware failure.
                last_error = f"attempt {attempt}: {exc}"
                if attempt < self.retries:
                    time.sleep(self.retry_delay_s)
                continue
            except Exception as exc:  # noqa: BLE001 - report, never crash the loop
                return Reading(
                    sensor=self.name,
                    fields={"temperature": 0.0, "humidity": 0.0},
                    valid=False,
                    error=f"DHT read failed: {exc}",
                )

            if temperature is None or humidity is None:
                last_error = f"attempt {attempt}: empty reading"
                continue

            temperature = round(float(temperature), 1)
            humidity = round(float(humidity), 1)
            if not in_range(temperature, *TEMP_RANGE) or not in_range(humidity, *HUMIDITY_RANGE):
                return Reading(
                    sensor=self.name,
                    fields={"temperature": temperature, "humidity": humidity},
                    valid=False,
                    error="temperature or humidity outside physical range",
                    raw={"attempt": float(attempt)},
                )
            if not in_range(temperature, *DHT11_TEMP_RANGE) or not in_range(
                humidity, *DHT11_HUMIDITY_RANGE
            ):
                # Keep the value but flag it: a DHT11 reporting 60 C or 5 %RH is
                # probably miswired rather than measuring a real outdoor extreme.
                return Reading(
                    sensor=self.name,
                    fields={"temperature": temperature, "humidity": humidity},
                    valid=False,
                    error="reading outside DHT11 specification - check wiring",
                    raw={"attempt": float(attempt)},
                )

            return Reading(
                sensor=self.name,
                fields={"temperature": temperature, "humidity": humidity},
                raw={"attempt": float(attempt)},
            )

        return Reading(
            sensor=self.name,
            fields={"temperature": 0.0, "humidity": 0.0},
            valid=False,
            error=last_error,
        )

    def close(self) -> None:
        if self._owns_sensor:
            self._sensor.exit()
