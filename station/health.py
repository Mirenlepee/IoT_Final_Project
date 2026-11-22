"""Read Raspberry Pi health metrics without optional third-party packages."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


def read_cpu_temperature_c() -> float | None:
    for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
        try:
            raw = (zone / "temp").read_text(encoding="utf-8").strip()
            temperature = float(raw) / 1000.0
            if -100.0 <= temperature <= 150.0:
                return round(temperature, 1)
        except (OSError, ValueError):
            continue

    try:
        with open("/sys/class/hwmon/hwmon0/temp1_input", "r", encoding="utf-8") as source:
            temperature = float(source.read().strip()) / 1000.0
            if -100.0 <= temperature <= 150.0:
                return round(temperature, 1)
    except (OSError, ValueError):
        return None
    return None


def read_memory_usage_pct() -> float | None:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0])
        total = values["MemTotal"]
        available = values.get("MemAvailable")
        if not available:
            available = values["MemFree"] + values.get("Buffers", 0) + values.get("Cached", 0)
        if total <= 0:
            return None
        return round((1.0 - available / total) * 100.0, 1)
    except (KeyError, OSError, ValueError):
        return None


def read_load_1m() -> float | None:
    try:
        return round(os.getloadavg()[0], 2)
    except (AttributeError, OSError):
        return None


def read_disk_usage_pct(path: str = "/") -> float | None:
    try:
        usage = shutil.disk_usage(path)
        if usage.total <= 0:
            return None
        return round(usage.used / usage.total * 100.0, 1)
    except (OSError, PermissionError):
        return None


def read_pi_health() -> dict[str, Any]:
    return {
        "cpu_temp_c": read_cpu_temperature_c(),
        "load_1m": read_load_1m(),
        "mem_used_pct": read_memory_usage_pct(),
        "disk_used_pct": read_disk_usage_pct(),
    }
