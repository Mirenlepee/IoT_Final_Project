# Raspberry Pi 5 station setup

How to turn a blank microSD card into a headless Raspberry Pi 5 that can read the
Grove sensors. This document covers issue **#5** (*Prepare the Raspberry Pi 5: OS,
network, Python and Grove/GPIO libraries*); the sensor drivers themselves are
#7, #8 and #9, the MQTT broker is #16 and the enclosure is #31.

Target machine used throughout: **hostname `pi`**, user `station`, headless
Raspberry Pi OS Lite 64-bit, virtual environment at `/opt/nature-guess/venv`.

## Scope

| In scope (#5) | Out of scope |
|---|---|
| OS image, hostname, network, I2C | Reading and calibrating each sensor (#7–#9) |
| System packages and Python version | MQTT broker and sensor daemon (#16, #17) |
| `lgpio` / `gpiozero` on the Pi 5 | Portable power, RTC and enclosure (#31) |
| A verification script that proves all of the above | Game logic, API and web UI (#23–#28) |

## Hardware

| Item | Notes |
|---|---|
| Raspberry Pi 5 | Any RAM size is enough; the station is I/O bound |
| 27 W USB-C power supply | A Pi 5 on a weaker supply throttles and can reset the USB and GPIO rails. **Not optional.** |
| microSD, A2, 32 GB or more | Or NVMe, if a HAT is not occupying the slot |
| Grove Base Hat for Raspberry Pi | Provides the ADC that the analogue light sensor needs |
| Grove Light Sensor **v1.2** | Analogue photoresistor (LS06-S), no I2C address of its own |
| Grove Temperature & Humidity Sensor **v1.2** | Single-wire digital (DHT11 family) |
| Grove Ultrasonic Ranger | Single-wire digital, trigger and echo share the SIG pin |

## 1. Flash the card

Use [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and open the
customisation dialog (⚙ / *Edit settings*) before writing:

| Setting | Value |
|---|---|
| Device | Raspberry Pi 5 |
| Operating system | **Raspberry Pi OS Lite (64-bit)** — no desktop, headless |
| Hostname | `pi` |
| Username / password | `station` / (team password, not in the repository) |
| Wireless LAN | SSID, password, country `ES` |
| Locale | Time zone `Europe/Madrid`, keyboard `es` |
| SSH | *Allow public-key authentication only*, paste the team public key |

Then write, eject and boot. Wait about a minute, then:

```bash
ssh station@pi.local
```

> `pi.local` is the first name anyone tries, so it will collide with any other
> stock Raspberry Pi on the same network. If mDNS is blocked (common on campus
> Wi-Fi), find the address in the router's DHCP table instead, and give the
> station a DHCP reservation so it never changes.

## 2. First boot

Enable the interfaces and fix the locale, then reboot:

```bash
sudo raspi-config nonint do_i2c 0                       # enable I2C (0 = on)
sudo raspi-config nonint do_ssh 0
sudo raspi-config nonint do_timezone "Europe/Madrid"
sudo raspi-config nonint do_wifi_country ES
sudo reboot
```

After the reboot, the Grove Base Hat must be visible on the bus:

```bash
i2cdetect -y 1
```

```
     0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f
00:                         -- -- 04 -- -- -- -- -- -- -- -- --
10: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
20: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
30: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
40: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
50: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
60: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
70: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
```

The `04` in the first row is the Grove Base Hat's STM32 ADC controller, which
the light sensor is read through. Some HATs use an MM32 and answer at `08`
instead. Neither address after enabling I2C and rebooting means the HAT is not
seated properly — reseat it before going further.

## 3. Network

Raspberry Pi OS Bookworm and later use **NetworkManager**; `/etc/dhcpcd.conf`
no longer exists, so ignore any tutorial that tells you to edit it. Prefer a
DHCP reservation on the router. If the team decides on a fixed address:

```bash
nmcli device status
nmcli -t -f NAME,TYPE connection show

sudo nmcli connection modify "SSID" \
  ipv4.method manual \
  ipv4.addresses 192.168.1.50/24 \
  ipv4.gateway 192.168.1.1 \
  ipv4.dns "1.1.1.1"
sudo nmcli connection up "SSID"
```

## 4. Provision the software

```bash
git clone https://github.com/Mirenlepee/IoT_Final_Project.git
cd IoT_Final_Project
./station/scripts/provision_pi.sh
```

The script is idempotent and does the following:

1. `apt-get install` of `git`, `python3-venv`, `python3-dev`, `python3-pip`,
   `i2c-tools`, `build-essential` and `libgpiod` (bookworm ships `libgpiod2`,
   trixie `libgpiod3`; both are handled).
2. Enables I2C through `raspi-config` if it is still off.
3. Adds `station` to the `i2c` group.
4. Creates `/opt/nature-guess/venv` and installs
   [`station/requirements.txt`](../station/requirements.txt).

Reboot if it reports that it just enabled I2C, and log out and back in if it
added you to a group.

Once the versions on the Pi are verified, pin them:

```bash
./station/scripts/provision_pi.sh --freeze
git add station/requirements.lock.txt
```

## 5. Wiring

| Module | Base Hat port | Bus | Address / GPIO |
|---|---|---|---|
| Light Sensor v1.2 | `A0` | I2C via the HAT's STM32 ADC | `0x04`, ADC channel 0 |
| Temperature & Humidity v1.2 | `D5` | 1-wire | GPIO 5 |
| Ultrasonic Ranger | `D16` | 1-wire | GPIO 16 |

Notes:

- The `A` ports are not GPIO pins: they go to the ADC controller on the HAT,
  which is why the light sensor needs no address of its own. The channel number
  in software is the port number (`A0` → channel `0`).
- The `D` ports are the Pi's GPIO header. Grove's silkscreen number is the
  Broadcom GPIO number here, which is the same number the scripts expect.
- Leave `D18` and `D22` free for the LED and the buzzer of #10.
- **If `i2cdetect -y 1` shows `0x38`**, the temperature/humidity module is an
  I2C variant (DHT20/AHT20) rather than the single-wire DHT11. In that case #8
  should read it over `smbus2` and the `D5` wiring goes to any `I2C` port.

## 6. Verify

```bash
/opt/nature-guess/venv/bin/python station/scripts/check_env.py
```

Expected output on a healthy station (the values depend on the board, the kernel
and the light in the room):

```
Nature Guess - Raspberry Pi environment check (issue #5)
2026-11-12 18:20:11

[ ok ] architecture: aarch64 (expected aarch64, i.e. a 64-bit image)
[ ok ] board: Raspberry Pi 5 Model B Rev 1.0
[ ok ] operating system: Debian GNU/Linux 12 (bookworm)
[ ok ] kernel: 6.6.51+rpt-rpi-2712
[ ok ] python: 3.11.2 (/opt/nature-guess/venv)
[ ok ] I2C bus: /dev/i2c-1
[ ok ] I2C devices: 0x04
         - 0x04 Grove Base Hat ADC (STM32F030F4)
[ ok ] Grove Base Hat: Grove Base Hat for Raspberry Pi at 0x04 (PID 0x0004, firmware 2)
[ ok ] light sensor (A0): raw 812, 815, 810 of 4095, 1310 mV, 39.8 % of supply
[ ok ] GPIO chip: gpiochip0 opened through lgpio
[ ok ] gpiozero pin factory: LGPIOFactory
[ ok ] temperature & humidity sensor: 19.4 C, 61.0 %RH on GPIO5 (attempt 1)
[ ok ] ultrasonic sensor: on GPIO16: 176 cm, 175 cm, 176 cm

summary: 13 ok, 0 warnings, 0 failed
Ready. Per-sensor wiring and calibration are tracked in #7, #8 and #9.
```

Options: `--light-channel`, `--dht-pin`, `--ultrasonic-pin` match the wiring
above, `--strict` also fails on sensor warnings. Exit codes: `0` ready, `1` a
required check failed, `2` `--strict` and a warning.

Copy the real output into the pull request for #5 — it is the evidence that the
task is done.

## 7. Why the Pi 5 needs different libraries

The Pi 5 routes its GPIO pins through the RP1 southbridge chip, and the
long-standing `RPi.GPIO` library does not support it. That single fact drives
most of the choices here:

| Library | Pi 5 | Used here |
|---|---|---|
| `RPi.GPIO` | No | No |
| `grove.py` (Seeed examples) | No — imports `RPi.GPIO` | No |
| `gpiozero` + `lgpio` | Yes | Yes, for GPIO, LED, buzzer and the ultrasonic |
| `smbus2` | Yes | Yes, for the Base Hat ADC controller and any I2C sensor |
| `adafruit-blinka` + `adafruit-circuitpython-dht` | Yes | Yes, for the DHT11 |
| `pigpio` | No (unmaintained for Pi 5) | No |

The cost of that support is timing. The DHT11 protocol needs microsecond edge
resolution, and Linux does not guarantee it, so a proportion of reads fail. The
driver in #8 must treat a failed read as *no reading* (retry, then mark the
sample invalid) rather than an exception that kills the daemon. The ultrasonic
ranger has the same weakness at a smaller scale: reject outliers before scoring
them. Both are ordinary robustness work, not a blocker — but budget for it.

If the DHT11 turns out to be unreliable in the outdoor test (#41), replacing it
with an I2C module (DHT20, SHT31, AHT20) removes the timing problem entirely.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `i2cdetect` shows nothing | I2C disabled (section 2) or HAT not fully seated. Check `/boot/firmware/config.txt` for `dtparam=i2c_arm=on` |
| `i2cdetect` shows devices but neither `0x04` nor `0x08` | The Grove Base Hat is not the board you plugged in; the ADC is on the HAT, not the Pi |
| `PermissionError: /dev/i2c-1` | User not in the `i2c` group: `sudo usermod -aG i2c station`, then log out and back in |
| `cannot open gpiochip0` | Same, for the `gpio` group |
| `error: externally-managed-environment` | `pip install` was run outside the venv (PEP 668). Use `/opt/nature-guess/venv/bin/python -m pip ...` |
| `ModuleNotFoundError: RPi` | A tutorial's code was copied. Use `gpiozero`/`lgpio` instead (section 7) |
| DHT reads fail intermittently | Expected on a Pi 5; retry in the driver (#8) |
| `pi.local` does not resolve | mDNS is blocked or another Pi owns the name; use the IP address |
| Pi throttles or resets under load | Power supply is below 27 W, or the cable is thin |

## 9. Verification record

Fill this in on the real station when #5 is closed, and paste the
`check_env.py` output in the pull request.

| Field | Value |
|---|---|
| Date | |
| Board | |
| OS / kernel | |
| Python | |
| `i2cdetect -y 1` | |
| `check_env.py` summary | |

## References

- [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and
  [configuration](https://www.raspberrypi.com/documentation/computers/configuration.html)
- [gpiozero documentation](https://gpiozero.readthedocs.io/) — pin factories,
  `DistanceSensor`, `LED`, `Buzzer`
- [lgpio documentation](https://abyz.me.uk/lg/py_lgpio.html)
- [Grove Base Hat for Raspberry Pi](https://wiki.seeedstudio.com/Grove_Base_Hat_for_Raspberry_Pi/)
- [Grove Light Sensor](https://wiki.seeedstudio.com/Grove-Light_Sensor/)
- [Grove Temperature & Humidity Sensor (DHT11)](https://wiki.seeedstudio.com/Grove-TemperatureAndHumidity_Sensor/)
- [Grove Ultrasonic Ranger](https://wiki.seeedstudio.com/Grove-Ultrasonic_Ranger/)
