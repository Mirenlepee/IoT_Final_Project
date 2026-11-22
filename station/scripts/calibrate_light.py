#!/usr/bin/env python3
"""Fit the light sensor's raw-to-lux curve from reference measurements.

Take a few readings at different illumination levels and write down the ADC raw
value (or use ``read_sensors.py --json``) next to a reference lux value from a
phone light-meter app or a proper meter. Then:

    station/scripts/calibrate_light.py \
        --pair 12:20 --pair 400:500 --pair 900:2800 --pair 1800:10500 \
        --output station/sensors/calibration/light.json

Aim for 8-10 pairs spread over indoor, shade, overcast and direct sun. The
fitted coefficients are committed so every station uses the same curve.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from station.sensors.light import fit_power_law, save_calibration  # noqa: E402


def parse_pair(text: str) -> tuple[float, float]:
    """Parse ``RAW:LUX`` such as ``812:500``."""
    try:
        raw, lux = text.split(":", 1)
        return float(raw), float(lux)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected RAW:LUX, got {text!r}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--pair", action="append", type=parse_pair, required=True,
        metavar="RAW:LUX", help="one reference measurement (repeat for more)",
    )
    parser.add_argument("--output", type=Path, help="write the calibration JSON here")
    args = parser.parse_args(argv)

    calibration = fit_power_law(args.pair)
    print(f"samples : {calibration.n}")
    print(f"a       : {calibration.a:.6g}")
    print(f"b       : {calibration.b:.6g}")
    print(f"R^2     : {calibration.r2:.4f}")
    if calibration.r2 < 0.9:
        print("warning: R^2 is low; add more measurements across the lux range")

    if args.output:
        save_calibration(args.output, calibration)
        print(f"wrote   : {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
