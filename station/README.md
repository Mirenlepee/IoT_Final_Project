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
| `requirements.txt` | Runtime dependencies (Pi 5 GPIO stack, I2C, DHT) |
| `requirements-dev.txt` | Runtime dependencies plus `pytest` |
| `sensors/` | *Planned* — sensor abstraction with a simulated mode (#14) |
| `actuators/` | *Planned* — LED, buzzer and LCD drivers (#10, #11) |
| `daemon/` | *Planned* — periodic sampling and MQTT publishing (#17) |

## Hardware

| Module | Base Hat port | Interface | Address / pin |
|---|---|---|---|
| Grove Light Sensor v1.2 | `A0` | I2C via the HAT's STM32 ADC | `0x04`, ADC channel 0 |
| Grove Temperature & Humidity Sensor v1.2 | `D5` | 1-wire | GPIO 5 |
| Grove Ultrasonic Ranger | `D16` | 1-wire | GPIO 16 |

`D18` and `D22` are kept free for the LED and buzzer.

## Environment check

```bash
/opt/nature-guess/venv/bin/python station/scripts/check_env.py --help
```

It exits `0` when the host is ready, `1` when a required check fails and `2`
with `--strict` when a sensor only warns. Paste its output in the pull request
when closing a hardware issue.

## Pi 5 note

The Pi 5 does not support `RPi.GPIO`, so the Seeed `grove.py` examples do not
run on it. This station uses `gpiozero` with the `lgpio` backend for GPIO and
`smbus2` for I2C — see section 7 of the setup guide.
