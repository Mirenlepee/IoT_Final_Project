#!/usr/bin/env python3
"""Check that this Raspberry Pi is ready to run the Nature Guess station.

Verifies the things issue #5 owns: a 64-bit Raspberry Pi OS, the I2C bus with
the Grove Base Hat on it, a working Pi 5 GPIO stack, and an importable and
readable set of sensor libraries. It is the evidence that closes #5: run it on
the station and paste the output into the pull request.

Sensor wiring checks belong to #7 (light), #8 (temperature and humidity) and #9
(ultrasonic); here they are best-effort and only produce warnings.

    /opt/nature-guess/venv/bin/python station/scripts/check_env.py
    /opt/nature-guess/venv/bin/python station/scripts/check_env.py --strict

Exit status: 0 = ready, 1 = a required check failed, 2 = --strict and a warning.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# The Base Hat register protocol lives in station/sensors/base_hat_adc.py so the
# environment check and the light sensor share a single implementation. Add the
# repo root to sys.path because this script is invoked directly with python.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from station.sensors.base_hat_adc import (  # noqa: E402
    BASE_HAT_ADDRESSES,
    PID_NAMES,
    identify,
    read_adc,
)
from station.sensors.ultrasonic import UltrasonicSensor  # noqa: E402

I2C_BUS = 1

# Addresses the Grove ecosystem is likely to put on the bus, so the report can
# name a device instead of just printing a number.
KNOWN_DEVICES = {
    0x04: "Grove Base Hat ADC (STM32F030F4)",
    0x08: "Grove Base Hat ADC (MM32F031)",
    0x27: "I2C LCD (PCF8574 backpack)",
    0x29: "Grove Digital Light Sensor (TSL2561)",
    0x38: "temperature & humidity sensor (AHT20/DHT20)",
    0x3E: "Grove LCD (Seeed 16x2)",
    0x62: "Grove RGB LCD",
    0x76: "BME280/BME680",
}

OK, WARN, FAIL = "ok", "warn", "fail"
SYMBOL = {OK: "[ ok ]", WARN: "[warn]", FAIL: "[FAIL]"}


class Report:
    """Collects check results while printing them in the order they happen."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, str]] = []

    def add(self, status: str, name: str, detail: str = "") -> None:
        self.rows.append((status, name))
        line = f"{SYMBOL[status]} {name}"
        if detail:
            line += f": {detail}"
        print(line)

    def count(self, status: str) -> int:
        return sum(1 for row_status, _ in self.rows if row_status == status)


def read_text(path: str, default: str = "") -> str:
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return default


# --- Host --------------------------------------------------------------------


def check_host(report: Report) -> None:
    machine = platform.machine()
    report.add(
        OK if machine == "aarch64" else FAIL,
        "architecture",
        f"{machine} (expected aarch64, i.e. a 64-bit image)",
    )

    model = read_text("/proc/device-tree/model").replace("\x00", "")
    report.add(OK if model.startswith("Raspberry Pi") else WARN, "board", model or "not a Raspberry Pi")

    distro = "unknown"
    for line in read_text("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            distro = line.split("=", 1)[1].strip('"')
    report.add(OK if distro != "unknown" else WARN, "operating system", distro)
    report.add(OK, "kernel", platform.release())

    in_venv = sys.prefix != sys.base_prefix
    report.add(
        OK if in_venv else WARN,
        "python",
        f"{platform.python_version()} ({sys.prefix})"
        + ("" if in_venv else " - not inside the project virtual environment"),
    )


# --- I2C ---------------------------------------------------------------------


def scan_i2c(report: Report) -> set[int]:
    """Return the I2C addresses that answered, using i2cdetect when available."""
    found: set[int] = set()

    if shutil.which("i2cdetect"):
        try:
            result = subprocess.run(
                ["i2cdetect", "-y", str(I2C_BUS)],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            report.add(WARN, "I2C scan", f"i2cdetect could not run: {exc}")
        else:
            for line in result.stdout.splitlines():
                _, separator, cells = line.partition(":")
                if not separator:
                    continue
                for token in cells.split():
                    if re.fullmatch(r"[0-9a-f]{2}", token):
                        found.add(int(token, 16))
            return found

    # No i2c-tools: probe the usable address range directly.
    try:
        from smbus2 import SMBus
    except ImportError:
        report.add(WARN, "I2C scan", "install i2c-tools or smbus2 to scan the bus")
        return found

    try:
        with SMBus(I2C_BUS) as bus:
            for address in range(0x03, 0x78):
                try:
                    bus.read_byte(address)
                except OSError:
                    continue
                found.add(address)
    except OSError as exc:
        report.add(WARN, "I2C scan", f"cannot open /dev/i2c-{I2C_BUS}: {exc}")

    return found


def check_i2c_bus(report: Report) -> set[int] | None:
    device = Path(f"/dev/i2c-{I2C_BUS}")
    if not device.exists():
        report.add(
            FAIL,
            "I2C bus",
            f"{device} missing - enable it with 'sudo raspi-config nonint do_i2c 0', then reboot",
        )
        return None

    report.add(OK, "I2C bus", str(device))

    found = scan_i2c(report)
    if not found:
        report.add(
            FAIL,
            "I2C devices",
            "nothing answered - is the Grove Base Hat fully seated on the header?",
        )
        return found

    report.add(OK, "I2C devices", ", ".join(f"0x{address:02x}" for address in sorted(found)))
    for address, label in sorted(KNOWN_DEVICES.items()):
        if address in found:
            print(f"         - 0x{address:02x} {label}")
    return found


def check_base_hat(report: Report, found: set[int]) -> int | None:
    """Identify the Base Hat on the bus and return its I2C address."""
    try:
        from smbus2 import SMBus
    except ImportError:
        report.add(FAIL, "Grove Base Hat", "smbus2 is not installed - run station/scripts/provision_pi.sh")
        return None

    for address in BASE_HAT_ADDRESSES:
        if address not in found:
            continue
        try:
            with SMBus(I2C_BUS) as bus:
                info = identify(bus, address)
        except OSError:
            continue
        if info:
            pid, firmware = info
            name = PID_NAMES.get(pid)
        else:
            name = None
        if name:
            report.add(
                OK,
                "Grove Base Hat",
                f"{name} at 0x{address:02x} (PID 0x{pid:04x}, firmware {firmware})",
            )
            return address

    report.add(
        FAIL,
        "Grove Base Hat",
        f"no known product ID at {' or '.join(f'0x{addr:02x}' for addr in BASE_HAT_ADDRESSES)}",
    )
    return None


def check_light_sensor(report: Report, channel: int, address: int) -> None:
    try:
        from smbus2 import SMBus
    except ImportError:
        report.add(FAIL, "light sensor", "smbus2 is not installed - run station/scripts/provision_pi.sh")
        return

    try:
        with SMBus(I2C_BUS) as bus:
            readings = [read_adc(bus, address, channel) for _ in range(3)]
    except OSError as exc:
        report.add(FAIL, f"light sensor (A{channel})", f"Base Hat ADC read failed: {exc}")
        return

    raws = ", ".join(str(raw) for raw, _, _ in readings)
    millivolts, ratio = readings[-1][1], readings[-1][2]
    report.add(
        OK,
        f"light sensor (A{channel})",
        f"raw {raws} of 4095, {millivolts} mV, {ratio:.1f} % of supply",
    )
    if max(mv for _, mv, _ in readings) < 10:
        report.add(
            WARN,
            f"light sensor (A{channel})",
            "reads almost zero - sensor unplugged, or the station is in the dark",
        )


# --- GPIO --------------------------------------------------------------------


def check_gpio(report: Report) -> None:
    try:
        import lgpio
    except ImportError:
        report.add(FAIL, "lgpio", "not installed - run station/scripts/provision_pi.sh")
    else:
        try:
            handle = lgpio.gpiochip_open(0)
            lgpio.gpiochip_close(handle)
        except Exception as exc:  # noqa: BLE001 - any lgpio error means "not usable"
            report.add(
                FAIL,
                "GPIO chip",
                f"cannot open gpiochip0: {exc} (is {os.environ.get('USER', 'your user')} in the gpio group?)",
            )
        else:
            report.add(OK, "GPIO chip", "gpiochip0 opened through lgpio")

    try:
        from gpiozero import Device
    except ImportError:
        report.add(FAIL, "gpiozero", "not installed - run station/scripts/provision_pi.sh")
        return

    try:
        Device.ensure_pin_factory()
    except Exception:  # noqa: BLE001 - older gpiozero creates the factory on demand
        pass

    factory = getattr(Device, "pin_factory", None)
    name = type(factory).__name__ if factory else "none"
    if "lgpio" in name.lower():
        report.add(OK, "gpiozero pin factory", name)
    else:
        report.add(WARN, "gpiozero pin factory", f"{name} (expected LGPIOFactory on a Pi 5)")


# --- Sensors (best effort, owned by #7-#9) -----------------------------------


def check_dht_sensor(report: Report, pin: int) -> None:
    try:
        import adafruit_dht
        import board
    except ImportError as exc:
        report.add(WARN, "DHT sensor", f"library not available ({exc})")
        return

    board_pin = getattr(board, f"D{pin}", None)
    if board_pin is None:
        report.add(WARN, "DHT sensor", f"board.D{pin} is not defined for this board")
        return

    sensor = None
    try:
        sensor = adafruit_dht.DHT11(board_pin, use_pulseio=False)
        for attempt in range(1, 4):
            try:
                temperature = sensor.temperature
                humidity = sensor.humidity
            except RuntimeError:
                time.sleep(1.0)
                continue
            if temperature is not None and humidity is not None:
                report.add(
                    OK,
                    "temperature & humidity sensor",
                    f"{temperature:.1f} C, {humidity:.1f} %RH on GPIO{pin} (attempt {attempt})",
                )
                return
        report.add(WARN, "temperature & humidity sensor", f"no valid reading on GPIO{pin} after 3 attempts")
    except Exception as exc:  # noqa: BLE001 - reported, not fatal
        report.add(WARN, "temperature & humidity sensor", f"GPIO{pin}: {exc}")
    finally:
        if sensor is not None:
            try:
                sensor.exit()
            except Exception:  # noqa: BLE001
                pass


def check_ultrasonic_sensor(report: Report, pin: int) -> None:
    sensor = None
    try:
        # Exactly what the station daemon reads (#9), 2-400 cm filter included.
        sensor = UltrasonicSensor(pin=pin)
        distances = []
        for _ in range(3):
            reading = sensor.read()
            if not reading.valid:
                report.add(WARN, "ultrasonic sensor", f"GPIO{pin}: {reading.error}")
                return
            distances.append(reading.fields["distance"])
        report.add(
            OK,
            "ultrasonic sensor",
            "on GPIO{}: {}".format(pin, ", ".join(f"{distance:.0f} cm" for distance in distances)),
        )
    except ImportError:
        report.add(WARN, "ultrasonic sensor", "gpiozero is not installed")
    except Exception as exc:  # noqa: BLE001 - reported, not fatal
        report.add(WARN, "ultrasonic sensor", f"GPIO{pin}: {exc}")
    finally:
        if sensor is not None:
            try:
                sensor.close()
            except Exception:  # noqa: BLE001
                pass


# --- Entry point -------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check that this Raspberry Pi is ready to run the Nature Guess station.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--light-channel", type=int, default=0, help="ADC channel of the light sensor, 0-3 (default: 0)")
    parser.add_argument("--dht-pin", type=int, default=22, help="GPIO of the temperature/humidity sensor (default: 22, port D22)")
    parser.add_argument("--ultrasonic-pin", type=int, default=16, help="GPIO of the ultrasonic SIG pin (default: 16)")
    parser.add_argument("--strict", action="store_true", help="treat sensor warnings as failures")
    args = parser.parse_args(argv)

    print("Nature Guess - Raspberry Pi environment check (issue #5)")
    print(time.strftime("%Y-%m-%d %H:%M:%S"))
    print()

    report = Report()
    check_host(report)
    found = check_i2c_bus(report)

    hat_address = check_base_hat(report, found) if found else None
    if hat_address is not None:
        check_light_sensor(report, args.light_channel, hat_address)

    check_gpio(report)
    check_dht_sensor(report, args.dht_pin)
    check_ultrasonic_sensor(report, args.ultrasonic_pin)

    print()
    print(
        f"summary: {report.count(OK)} ok, "
        f"{report.count(WARN)} warnings, "
        f"{report.count(FAIL)} failed"
    )

    if report.count(FAIL):
        print("NOT ready: fix the failures above before closing #5.")
        return 1
    if args.strict and report.count(WARN):
        print("--strict: warnings count as failures.")
        return 2

    print("Ready. Per-sensor wiring and calibration are tracked in #7, #8 and #9.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
