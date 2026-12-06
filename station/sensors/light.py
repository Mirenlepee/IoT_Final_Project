"""Grove Light Sensor v1.2 on a Grove Base Hat analogue port (#7).

The module is a photoresistor in a voltage divider: its response is non-linear
and varies between individual sensors. There is no single datasheet formula for
lux, so the conversion is a power law whose coefficients are measured with
``scripts/calibrate_light.py``. Until that is done a documented provisional
curve is used and the Reading is marked ``calibrated=False``.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .base import Reading, median
from .base_hat_adc import BaseHatADC

ADC_MAX = 4095
# Provisional curve: roughly 500 lux at raw 400 and 10 klx at raw 2000.
PROVISIONAL_CALIBRATION = (0.00717, 1.861)


@dataclass(frozen=True)
class LightCalibration:
    """Coefficients of ``lux = a * raw ** b``."""

    a: float
    b: float
    r2: float = 0.0
    n: int = 0
    provisional: bool = False

    def as_dict(self) -> dict[str, float | int | bool]:
        return {"a": self.a, "b": self.b, "r2": self.r2, "n": self.n,
                "provisional": self.provisional}


def raw_to_lux(raw: float, calibration: LightCalibration | None = None) -> float:
    """Convert one ADC raw value to lux using the fitted power law."""
    if raw < 0:
        raise ValueError("raw ADC value cannot be negative")
    calibration = calibration or LightCalibration(*PROVISIONAL_CALIBRATION, provisional=True)
    return calibration.a * raw ** calibration.b


def fit_power_law(pairs: Sequence[tuple[float, float]]) -> LightCalibration:
    """Least-squares fit of log(lux) = log(a) + b * log(raw).

    ``pairs`` are (raw ADC, reference lux) measurements. Fitting in log space
    keeps the errors proportional, which suits a photoresistor covering several
    orders of magnitude.
    """
    points = [(raw, lux) for raw, lux in pairs if raw > 0 and lux > 0]
    if len(points) < 2:
        raise ValueError("at least two positive (raw, lux) pairs are required")

    xs = [math.log(raw) for raw, _ in points]
    ys = [math.log(lux) for _, lux in points]
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    sxx = sum((x - x_mean) ** 2 for x in xs)
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True))
    if sxx == 0:
        raise ValueError("all raw values are identical; cannot fit a curve")

    b = sxy / sxx
    log_a = y_mean - b * x_mean
    a = math.exp(log_a)
    ss_res = sum((y - (log_a + b * x)) ** 2 for x, y in zip(xs, ys, strict=True))
    ss_tot = sum((y - y_mean) ** 2 for y in ys)
    r2 = 1 - ss_res / ss_tot if ss_tot else 1.0
    return LightCalibration(a=a, b=b, r2=r2, n=len(points))


def load_calibration(path: Path | None) -> LightCalibration | None:
    """Read a saved calibration; return None if it is missing or unreadable."""
    if path is None:
        return None
    try:
        data: Mapping[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        return LightCalibration(
            a=float(data["a"]),
            b=float(data["b"]),
            r2=float(data.get("r2", 0.0)),
            n=int(data.get("n", 0)),
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return None


def save_calibration(path: Path, calibration: LightCalibration) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(calibration.as_dict(), indent=2) + "\n", encoding="utf-8")


class LightSensor:
    """Read the light sensor through the HAT ADC and return lux."""

    name = "light"
    fields = ("light",)
    min_interval_s = 0.05

    def __init__(
        self,
        channel: int = 0,
        adc: BaseHatADC | None = None,
        calibration_path: Path | None = None,
        samples: int = 5,
    ) -> None:
        self.channel = channel
        self.samples = samples
        self._owns_adc = adc is None
        self._adc = adc if adc is not None else BaseHatADC()
        saved = load_calibration(calibration_path)
        self.calibration = saved or LightCalibration(
            *PROVISIONAL_CALIBRATION, provisional=True
        )
        self.calibrated = saved is not None

    def read(self) -> Reading:
        raws: list[int] = []
        millivolts = 0
        ratio = 0.0
        try:
            for _ in range(self.samples):
                raw, millivolts, ratio = self._adc.read(self.channel)
                raws.append(raw)
        except OSError as exc:
            return Reading(
                sensor=self.name,
                fields={"light": 0.0},
                valid=False,
                error=f"Base Hat ADC read failed: {exc}",
                calibrated=self.calibrated,
            )

        # 0 and 4095 are saturation/clipping, not usable measurements.
        usable = [raw for raw in raws if 0 < raw < ADC_MAX]
        if not usable:
            return Reading(
                sensor=self.name,
                fields={"light": 0.0},
                valid=False,
                error="ADC saturated or light sensor unplugged",
                raw={"adc": float(raws[-1])},
                calibrated=self.calibrated,
            )

        raw = median(usable)
        lux = raw_to_lux(raw, self.calibration)
        return Reading(
            sensor=self.name,
            fields={"light": round(lux, 1)},
            valid=0 <= lux <= 100_000,
            error="lux outside plausible range" if not 0 <= lux <= 100_000 else None,
            raw={"adc": float(raw), "mv": float(millivolts), "ratio_percent": ratio},
            calibrated=self.calibrated,
        )

    def close(self) -> None:
        if self._owns_adc:
            self._adc.close()
