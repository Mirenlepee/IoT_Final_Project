"""Walk conditions: turn readings into a simple verdict (good / fair / poor).

Pure Python with no I/O, so the API, the station's actuator rules (#22) and the
tests share exactly the same thresholds. The thresholds are specified and
justified in ``docs/conditions.md`` (#21); change them there and here together.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from enum import Enum


class Level(str, Enum):
    """Verdict for a walk. ``UNKNOWN`` means there was no data to judge."""

    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    UNKNOWN = "unknown"

    @property
    def severity(self) -> int:
        """Order used to pick the worst level (unknown never wins)."""
        return {"unknown": -1, "good": 0, "fair": 1, "poor": 2}[self.value]


@dataclass(frozen=True)
class Bands:
    """Thresholds of one factor. ``None`` means the factor has no limit on that side.

    Every band includes its lower edge and excludes its upper edge (the same
    convention as Grafana thresholds), so every value falls into exactly one band:

    - ``value < poor_below``                        → poor (too low)
    - ``poor_below <= value < fair_below``          → fair (low)
    - ``fair_below <= value < fair_from``           → good
    - ``fair_from <= value < poor_from``            → fair (high)
    - ``value >= poor_from``                        → poor (too high)
    """

    unit: str
    poor_below: float | None = None
    fair_below: float | None = None
    fair_from: float | None = None
    poor_from: float | None = None
    # Codes and messages for the reasons, low side then high side.
    low: tuple[str, str] = ("", "")
    high: tuple[str, str] = ("", "")

    def classify(self, value: float) -> tuple[Level, str, str]:
        """Level of a value, with the reason code and message (empty when good)."""
        if self.poor_below is not None and value < self.poor_below:
            return Level.POOR, f"{self.low[0]}_poor", self.low[1]
        if self.fair_below is not None and value < self.fair_below:
            return Level.FAIR, f"{self.low[0]}_fair", self.low[1]
        if self.poor_from is not None and value >= self.poor_from:
            return Level.POOR, f"{self.high[0]}_poor", self.high[1]
        if self.fair_from is not None and value >= self.fair_from:
            return Level.FAIR, f"{self.high[0]}_fair", self.high[1]
        return Level.GOOD, "", ""


# Thresholds of each factor (see docs/conditions.md for why these numbers).
THRESHOLDS: dict[str, Bands] = {
    "temperature": Bands(
        unit="°C", poor_below=5, fair_below=12, fair_from=24, poor_from=30,
        low=("cold", "It is cold"), high=("hot", "It is hot"),
    ),
    "humidity": Bands(
        unit="%", poor_below=20, fair_below=30, fair_from=80, poor_from=95,
        low=("dry", "The air is very dry"), high=("humid", "The air is very humid (fog or rain likely)"),
    ),
    "light": Bands(
        unit="lux", poor_below=100, fair_below=1000,
        low=("dark", "It is getting dark"),
    ),
    "uv_index": Bands(
        unit="", fair_from=6, poor_from=8,
        high=("uv", "The UV index is high, protect yourself from the sun"),
    ),
}

# Hot and humid at the same time feels worse than either alone.
MUGGY_TEMPERATURE = 27.0
MUGGY_HUMIDITY = 70.0

# Labels of the Open Data Euskadi air-quality index (#30). Labels seen in 2026:
# "Muy buena", "Buena", "Regular", "Malo". The rest of the scale is mapped by
# meaning, so that a label we have not seen yet still works.
AIR_QUALITY_LEVELS: dict[str, Level] = {
    "muy buena": Level.GOOD,
    "buena": Level.GOOD,
    "razonablemente buena": Level.GOOD,
    "regular": Level.FAIR,
    "mejorable": Level.FAIR,
    "malo": Level.POOR,
    "mala": Level.POOR,
    "muy malo": Level.POOR,
    "muy mala": Level.POOR,
    "desfavorable": Level.POOR,
    "muy desfavorable": Level.POOR,
    "extremadamente desfavorable": Level.POOR,
}

# Factors read by the station itself; distance is not a weather condition.
SENSOR_FACTORS = ("temperature", "humidity", "light")


@dataclass(frozen=True)
class Reason:
    """Why the verdict is not good. ``code`` is stable, for translations and rules."""

    factor: str
    level: Level
    code: str
    message: str
    value: float | str


@dataclass(frozen=True)
class Verdict:
    """Combined verdict: the worst level of all the factors that have data."""

    level: Level
    reasons: tuple[Reason, ...]
    missing: tuple[str, ...]

    def to_dict(self) -> dict:
        """JSON-ready form for the API."""
        data = asdict(self)
        data["level"] = self.level.value
        for reason in data["reasons"]:
            reason["level"] = reason["level"].value
        data["reasons"] = list(data["reasons"])
        data["missing"] = list(self.missing)
        return data


def classify(
    readings: Mapping,
    air_quality: str | None = None,
    uv_index: float | None = None,
) -> Verdict:
    """Classify the conditions for a walk.

    ``readings`` is either a whole sensor reading (``docs/schemas``, with a
    ``values`` object) or just the ``values`` mapping. ``None`` values mean the
    sensor had no valid reading; they are listed in ``missing`` and ignored.
    ``air_quality`` is the index label of the nearest official station and
    ``uv_index`` the forecast UV (both optional external data, #37).

    The verdict is the worst level of any factor. If no factor has data, the
    level is ``UNKNOWN``.
    """
    values = readings.get("values", readings)
    reasons: list[Reason] = []
    missing: list[str] = []
    evaluated = 0

    for factor in SENSOR_FACTORS:
        value = values.get(factor)
        if value is None:
            missing.append(factor)
            continue
        evaluated += 1
        level, code, message = THRESHOLDS[factor].classify(value)
        if level is not Level.GOOD:
            reasons.append(Reason(factor, level, code, message, value))

    temperature, humidity = values.get("temperature"), values.get("humidity")
    if (
        temperature is not None and humidity is not None
        and temperature >= MUGGY_TEMPERATURE and humidity >= MUGGY_HUMIDITY
    ):
        reasons.append(
            Reason("temperature", Level.POOR, "muggy_poor", "It is hot and humid", temperature)
        )

    if uv_index is not None:
        evaluated += 1
        level, code, message = THRESHOLDS["uv_index"].classify(uv_index)
        if level is not Level.GOOD:
            reasons.append(Reason("uv_index", level, code, message, uv_index))

    if air_quality is not None:
        aq_level = AIR_QUALITY_LEVELS.get(air_quality.strip().lower())
        if aq_level is None:  # "Sin datos" or a label we do not know
            missing.append("air_quality")
        else:
            evaluated += 1
            if aq_level is not Level.GOOD:
                reasons.append(
                    Reason("air_quality", aq_level, f"air_quality_{aq_level.value}",
                           f"Air quality is '{air_quality}'", air_quality)
                )

    if evaluated == 0:
        return Verdict(Level.UNKNOWN, (), tuple(missing))
    # Poor reasons first: they are the ones the player should read.
    reasons.sort(key=lambda r: -r.level.severity)
    level = max((r.level for r in reasons), key=lambda lv: lv.severity, default=Level.GOOD)
    return Verdict(level, tuple(reasons), tuple(missing))


# --- Reuse outside Python ----------------------------------------------------

GRAFANA_COLORS = {Level.GOOD: "green", Level.FAIR: "yellow", Level.POOR: "red"}


def grafana_thresholds(factor: str) -> dict:
    """Grafana ``fieldConfig.defaults.thresholds`` for a factor, from THRESHOLDS.

    Paste the result into the panel of the dashboard (#19), so the colours in
    Grafana are the same bands as the verdict.
    """
    bands = THRESHOLDS[factor]
    edges = [bands.poor_below, bands.fair_below, bands.fair_from, bands.poor_from]
    # Probe just above each edge to get the level of the band that starts there.
    first = min((e for e in edges if e is not None)) - 1
    steps: list[dict[str, str | float | None]] = [
        {"color": GRAFANA_COLORS[bands.classify(first)[0]], "value": None}
    ]
    for edge in edges:
        if edge is not None:
            steps.append({"color": GRAFANA_COLORS[bands.classify(edge)[0]], "value": edge})
    return {"mode": "absolute", "steps": steps}
