"""Demo of the actuator rules (#22): "cover the light sensor" with scripted readings.

DEPENDENCY(#14, #17): the sensor abstraction and the daemon do not exist yet,
so this script feeds scripted readings instead of real ones. Once the daemon
calls ``ConditionsRules.on_reading()`` with real readings, the Definition of
Done of #22 is checked by covering the real light sensor (or warming the
temperature sensor) and this demo is only needed for development.

    # Laptop: simulated LED and buzzer, printed in the log
    python station/scripts/rules_demo.py

    # Raspberry Pi: real LED (D5) and buzzer (D18)
    /opt/nature-guess/venv/bin/python station/scripts/rules_demo.py --gpio
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # station/

from rules import GpioActuators, RecordingActuators, RuleEngine, Timing  # noqa: E402
from rules.hook import ConditionsRules  # noqa: E402

DAYLIGHT, COVERED = 20_000.0, 30.0


def reading(light: float, temperature: float = 18.0, seq: int = 0) -> dict:
    """A sensor reading following docs/schemas/sensor-reading.schema.json."""
    return {
        "v": 1, "station_id": "simulator", "spot_id": "demo", "ts": "2026-11-17T10:00:00.000Z",
        "seq": seq, "simulated": True,
        "values": {"temperature": temperature, "humidity": 60.0, "light": light, "distance": None},
        "status": {"temperature": "ok", "humidity": "ok", "light": "ok", "distance": "unavailable"},
    }


# (what happens, light, temperature, how many readings)
SCENARIO = [
    ("daylight", DAYLIGHT, 18.0, 3),
    ("light sensor covered", COVERED, 18.0, 4),
    ("uncovered again", DAYLIGHT, 18.0, 7),
    ("temperature sensor warmed up", DAYLIGHT, 31.0, 3),
    ("cooled down", DAYLIGHT, 18.0, 7),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gpio", action="store_true", help="drive the real LED and buzzer (on the Pi)")
    parser.add_argument("--interval", type=float, default=1.0, help="seconds between readings (daemon: 10)")
    args = parser.parse_args()
    # The Windows console is not UTF-8 by default and would fail on "°C" and "→".
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")

    actuators = GpioActuators() if args.gpio else RecordingActuators()
    # Short cooldown so the demo beeps on every change into "poor".
    rules = ConditionsRules(RuleEngine(actuators, timing=Timing(sound_cooldown_s=5)))

    seq = 0
    try:
        for label, light, temperature, count in SCENARIO:
            print(f"--- {label}: light {light:g} lux, temperature {temperature:g} °C")
            for _ in range(count):
                rules.on_reading(reading(light, temperature, seq))
                seq += 1
                time.sleep(args.interval)
    finally:
        if isinstance(actuators, GpioActuators):
            actuators.close()

    print("\nTriggers:", " → ".join(t.rule for t in rules.engine.history))


if __name__ == "__main__":
    main()
