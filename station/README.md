# station/

Code that runs on the Raspberry Pi 5: Grove sensor reading (light, temperature,
humidity, ultrasonic distance), actuators (LED, buzzer, LCD) and the sensor
daemon that publishes readings.

## Setup

The host preparation (OS image, network, I2C, Python environment, GPIO
libraries) is documented in [`docs/raspberry-pi-setup.md`](../docs/raspberry-pi-setup.md).
In short, on the station:

```bash
git clone https://github.com/Mirenlepee/IoT_Final_Project.git
cd IoT_Final_Project
./station/scripts/provision_pi.sh

/opt/nature-guess/venv/bin/python station/scripts/check_env.py
```

## Layout

| Path | Contents |
|---|---|
| `scripts/provision_pi.sh` | Installs packages, enables I2C and builds the virtual environment |
| `scripts/check_env.py` | Verifies the host, I2C bus, GPIO stack and sensors |
| `scripts/read_sensors.py` | Reads all sensors once or in a loop; `--json` for machine output |
| `requirements.txt` | Runtime dependencies (Pi 5 GPIO stack, I2C, DHT) |
| `requirements-dev.txt` | Runtime dependencies plus `pytest` |
| `sensors/` | Shared `Reading`/`Sensor` types, simulated mode and hardware drivers (#14, #7–#9) |
| `tests/` | Hardware-free unit tests (`python -m pytest station/tests`) |
| `actuators/` | *Planned* — LED, buzzer and LCD drivers (#10, #11) |
| `daemon/` | *Planned* — periodic sampling and MQTT publishing (#17) |

## Hardware

The full inventory, port allocation and wiring plan are in
[`docs/hardware.md`](../docs/hardware.md) — the single source of truth. In
short: light on `A0`, temperature/humidity on `D22` (GPIO22), ultrasonic on
`D16`, Red LED Button on `D5` (GPIO5/6) and buzzer on `D18`. Always power the Pi
off before plugging or unplugging Grove modules.

## Environment check

```bash
/opt/nature-guess/venv/bin/python station/scripts/check_env.py --help
```

It exits `0` when the host is ready, `1` when a required check fails and `2`
with `--strict` when a sensor only warns. Paste its output in the pull request
when closing a hardware issue.

## Reading sensors

```bash
/opt/nature-guess/venv/bin/python station/scripts/read_sensors.py --mode hardware
/opt/nature-guess/venv/bin/python station/scripts/read_sensors.py --mode simulated --json
```

Every sensor returns a `Reading` with named `fields` that match the InfluxDB
fields (`light`, `temperature`, `humidity`, `distance`). Failures are returned
as `valid=False` with an error message instead of raising, so one bad sensor
cannot stop the sampling loop.

Modes: `auto` (hardware on a Pi, simulated elsewhere), `hardware` (no fallback —
use it to verify wiring) and `simulated` (seeded, repeatable demo values). The
settings are listed in [`.env.example`](../.env.example) and default to the
ports in [`docs/hardware.md`](../docs/hardware.md).

### Light calibration

The light sensor is a photoresistor: raw ADC values mean little until the
raw→lux curve is fitted. Collect 8–10 reference pairs (ADC raw from
`read_sensors.py --json`, lux from a phone light-meter app) across indoor,
shade and direct sun, then generate the shared calibration file:

```bash
/opt/nature-guess/venv/bin/python station/scripts/calibrate_light.py \
  --pair 12:20 --pair 400:500 --pair 1800:10500 \
  --output station/sensors/calibration/light.json
```

Until this file exists, readings use a documented provisional curve and carry
`calibrated: false`, so nobody mistakes them for measured lux.

Run the hardware-free tests with:

```bash
python -m pytest station/tests
```

## Pi 5 note

The Pi 5 does not support `RPi.GPIO`, so the Seeed `grove.py` examples do not
run on it. This station uses `gpiozero` with the `lgpio` backend for GPIO and
`smbus2` for I2C — see section 7 of the setup guide.
