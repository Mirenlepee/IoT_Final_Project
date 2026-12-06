#!/usr/bin/env python3
"""Read the Nature Guess sensors once or in a loop.

This is the manual verification tool for #7-#9 and the shape the #17 daemon
will consume. It prints one line per Reading, or JSON objects with --json.

    /opt/nature-guess/venv/bin/python station/scripts/read_sensors.py
    /opt/nature-guess/venv/bin/python station/scripts/read_sensors.py --mode hardware --json
    /opt/nature-guess/venv/bin/python station/scripts/read_sensors.py --count 3 --interval 2
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Allow running as a plain script from the repository root without installing
# the station package.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from station.sensors import SENSOR_KINDS, StationConfig, build_sensor  # noqa: E402


def format_reading(reading) -> str:
    status = "ok  " if reading.valid else "FAIL"
    fields = ", ".join(f"{name}={value}" for name, value in reading.fields.items())
    detail = "" if reading.valid else f" ({reading.error})"
    return f"[{status}] {reading.sensor}: {fields}{detail}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("auto", "hardware", "simulated"), default="auto")
    parser.add_argument("--sensors", nargs="*", choices=SENSOR_KINDS, default=list(SENSOR_KINDS))
    parser.add_argument("--count", type=int, default=1, help="number of sampling cycles")
    parser.add_argument("--interval", type=float, default=None, help="seconds between cycles")
    parser.add_argument("--seed", type=int, default=1337, help="seed for simulated sensors")
    parser.add_argument("--json", action="store_true", help="emit one JSON object per reading")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    if args.count < 1:
        parser.error("--count must be at least 1")

    config = StationConfig(
        mode=args.mode,
        seed=args.seed,
        sample_interval_s=args.interval or 10.0,
    )
    selected = []
    try:
        # Build only the requested sensors. Building all of them up front made
        # --sensors useless for isolating a broken module: one failing driver
        # aborted the whole CLI even when it was not selected.
        for kind in args.sensors:
            try:
                selected.append((kind, build_sensor(kind, config)))
            except Exception as exc:  # noqa: BLE001 - CLI prints, no traceback
                print(f"error: could not initialise {kind} sensor: {exc}", file=sys.stderr)
                return 1

        for cycle in range(args.count):
            for _kind, sensor in selected:
                reading = sensor.read()
                if args.json:
                    print(json.dumps(reading.as_dict()))
                else:
                    print(format_reading(reading))
            if cycle + 1 < args.count:
                time.sleep(config.sample_interval_s)
    finally:
        for _, sensor in selected:
            sensor.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
