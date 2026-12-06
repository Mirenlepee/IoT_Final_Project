# Hardware inventory and wiring plan

This is the **single source of truth** for the physical Nature Guess station.
Every pin, port and I2C address used by #7–#11 is listed here; the other
documents link back to this file instead of keeping their own tables.

Target host: **Raspberry Pi 5** (64-bit Raspberry Pi OS Lite, hostname `pi`,
user `station`) with a **Grove Base Hat for Raspberry Pi**. Host preparation is
in [`raspberry-pi-setup.md`](raspberry-pi-setup.md); the verification script is
`station/scripts/check_env.py`.

> **Read before assembling:** the Base Hat is 3.3 V only, and Grove modules must
> never be plugged or unplugged while the Pi is powered. See
> [Electrical rules](#6-power-and-electrical-rules).

## 1. Inventory

All ten Grove modules below are physically available in the kit.

| # | Module | Kind | Used for | Status |
|---|---|---|---|---|
| 1 | Grove Red LED Button | actuator + input | Answer feedback / on-station confirm (#10, #11) | **planned** |
| 2 | Grove Buzzer | actuator | Answer feedback (#10) | **planned** |
| 3 | Grove Temperature & Humidity Sensor v1.2 | digital sensor | Climate question (#8) | **planned, MVP** |
| 4 | Grove LCD display (16×2, I2C) | output | Questions and score on the station (#11, Should) | planned, variant to confirm |
| 5 | Grove Moisture Sensor | analogue sensor | Optional soil-moisture question | optional, not in MVP |
| 6 | Grove Light Sensor v1.2 | analogue sensor (LS06-S photoresistor) | Light question (#7) | **planned, MVP** |
| 7 | Grove Servo | actuator | — | **not used** (see below) |
| 8 | Grove Mini PIR Motion Sensor | digital sensor | Optional presence/motion signal | optional, not in MVP |
| 9 | Grove Ultrasonic Ranger | digital sensor (single SIG pin) | Distance question (#9) | **planned, MVP** |
| 10 | Grove Relay | actuator | — | **not used** (see below) |

Host and power:

| Item | Notes |
|---|---|
| Raspberry Pi 5 | Any RAM size; the station is I/O bound |
| Grove Base Hat for Raspberry Pi | Provides the ADC, the Grove connectors and level handling |
| 27 W USB-C power supply | Mandatory — a weaker supply throttles the Pi 5 and can reset the USB/GPIO rails |
| microSD, A2, 32 GB+ | Or NVMe if the enclosure allows it |
| Power bank / battery, enclosure, RTC | Not needed for the MVP, since it does not support cell service yet and thus will not work outside |

### Why servo and relay are not wired

- **Servo:** a hobby servo needs a 5 V supply and a 5 V PWM signal. The Base Hat
  drives Grove ports at **3.3 V only**, so the servo would be underpowered and
  the signal out of spec. Using it would require a separate 5 V supply and a
  level shifter, which is out of scope for the MVP.
- **Relay:** the relay module switches mains voltage. Nature Guess has no load
  that needs switching, and bringing 230 V into the enclosure adds a safety
  risk for no benefit. Leave it in the box.

Both remain in the inventory so the list matches the kit; they simply have no
port assigned.

## 2. Grove Base Hat port map

| Group | Ports | Pi resource | Notes |
|---|---|---|---|
| Analogue | `A0`, `A2`, `A4`, `A6` | ADC channels 0–3 on the HAT controller | **Not GPIO.** Read through the HAT's I2C ADC (see §5) |
| Digital | `D5`, `D16`, `D18`, `D22`, `D24`, `D26` | BCM GPIO 5, 16, 18, 22, 24, 26 | Grove silkscreen number = Broadcom GPIO number |
| I2C | 3× Grove I2C sockets | BCM GPIO 2 (SDA) / 3 (SCL), `/dev/i2c-1` | All three sockets share the same bus; the HAT's own ADC is also on it |
| PWM | 1× Grove PWM socket | BCM GPIO 12 (PWM0) / 13 (PWM1) | `gpiozero` can also do software PWM on other GPIO pins |
| UART | 1× Grove UART socket | BCM GPIO 14 (TXD) / 15 (RXD) | Avoid: used by the serial console unless disabled |
| Spare GPIO | — | BCM GPIO 9, 10, 11 | Not broken out to a Grove socket on the HAT |

**3.3 V only.** Do not connect 5 V Grove modules and do not feed 5 V into any
analogue input.

### The `D5` special case

The Red LED Button has **two signals on one 4-pin Grove connector**:

| Wire | Function | Logic |
|---|---|---|
| SIG1 | LED (MOSFET driver) | high = LED on, low = off |
| SIG2 | Push button | pulled up; **low = pressed** |

Seeed's own example uses port `D5`, where both signal wires are available:
**SIG1 → GPIO5**, **SIG2 → GPIO6**. This is why the LED button gets `D5` and
the temperature/humidity sensor was moved to `D22`. On the other digital ports
only one signal is required by our modules, so the second wire is unused there.

## 3. Port allocation

`BCM` is the Broadcom GPIO number used in software; `pin` is the physical
header pin (1-based) on the Pi's 40-pin header, useful for a multimeter.

| HAT port | Module | Signals / interface | BCM | Physical pin | Issue | Role |
|---|---|---|---|---|---|---|
| `A0` | Light Sensor v1.2 | ADC channel 0 | — | — | #7 | **MVP** |
| `A2` | Moisture Sensor | ADC channel 1 | — | — | — | optional |
| `A4` | — | ADC channel 2 | — | — | — | free |
| `A6` | — | ADC channel 3 | — | — | — | free |
| `D5` | Red LED Button | SIG1 LED / SIG2 button | **5 / 6** | 29 / 31 | #10, #11 | **MVP** |
| `D16` | Ultrasonic Ranger | SIG (trigger + echo) | 16 | 36 | #9 | **MVP** |
| `D18` | Buzzer | SIG (software PWM) | 18 | 12 | #10 | **MVP** |
| `D22` | Temperature & Humidity v1.2 | SIG (single-wire digital) | 22 | 15 | #8 | **MVP** |
| `D24` | Mini PIR Motion Sensor | SIG (digital in) | 24 | 18 | — | optional |
| `D26` | — | — | 26 | 37 | — | free / reserve |
| I2C 1 | LCD display 16×2 | SDA / SCL | 2 / 3 | 3 / 5 | #11 | planned (Should) |
| I2C 2 | — | SDA / SCL | 2 / 3 | 3 / 5 | — | free / reserve |
| I2C 3 | — | SDA / SCL | 2 / 3 | 3 / 5 | — | free / reserve |
| PWM | — | PWM0 / PWM1 | 12 / 13 | 32 / 33 | — | free / reserve |
| UART | — | TXD / RXD | 14 / 15 | 8 / 10 | — | **avoid** (serial console) |
| — | Servo | — | — | — | — | not used (5 V required) |
| — | Relay | — | — | — | — | not used (mains) |

The three I2C sockets are electrically the same bus (`/dev/i2c-1`); the number
only identifies which physical socket a module is plugged into.

Current defaults of `station/scripts/check_env.py` match this table:
`--light-channel 0` (A0), `--dht-pin 22` (D22) and `--ultrasonic-pin 16` (D16).

## 4. I2C address map

Run `i2cdetect -y 1` with the Pi powered and the HAT seated. Expected devices:

| Address | Device | Where it comes from |
|---|---|---|
| `0x04` | Grove Base Hat ADC (STM32F030F4) | The HAT itself, **always** expected on the standard board |
| `0x08` | Grove Base Hat ADC (MM32F031) | Alternative HAT revision; use this instead of `0x04` if present |
| `0x27` or `0x3E` | I2C LCD 16×2 | Generic PCF8574 backpack (`0x27`) or Seeed's module (`0x3E`) |
| `0x38` | DHT20/AHT20 | Would mean the temp/humidity module is an I2C variant, not the v1.2 single-wire one |
| `0x29` | TSL2561 digital light sensor | Not our light sensor (ours is analogue on A0) |
| `0x76` | BME280/BME680 | Optional future sensor |

`check_env.py` identifies the HAT by reading its product ID (`0x0004` = Pi HAT,
`0x0005` = Pi Zero HAT) and its firmware version, so an unexpected device at
`0x04` is reported instead of being mistaken for an ADC.

## 5. ADC channel map

The analogue ports are wired to the HAT's controller, **not** to the Pi's GPIO.
Reading is done with `write_byte(address, register)` followed by
`read_word_data(address, register)`:

| Register | Meaning |
|---|---|
| `0x00` | Product ID (`0x0004` / `0x0005`) |
| `0x02` | Firmware version |
| `0x10 + ch` | Raw ADC value, 12 bit (0–4095) |
| `0x20 + ch` | Input voltage in mV |
| `0x29` | Grove supply voltage in mV |
| `0x30 + ch` | Input/supply ratio in 0.1 % steps |

| Channel | Port | Module |
|---|---|---|
| 0 | `A0` | Light Sensor v1.2 (MVP) |
| 1 | `A2` | Moisture Sensor (optional) |
| 2 | `A4` | free |
| 3 | `A6` | free |

The HAT is **not** an ADS1015. The ADS1015 configuration/conversion-register
protocol does not apply and produces a plausible-looking but wrong reading.

## 6. Power and electrical rules

1. **Power off before touching any Grove connector.** Seeed explicitly warns
   that hot-plugging can crash or damage the Pi and the modules. Shut down with
   `sudo shutdown -h now`, wait for the green LED to stop, then plug/unplug.
2. Use the **27 W Pi 5 power supply**. The Base Hat and several modules draw
   from the Pi's 3.3 V rail; an underpowered Pi resets the GPIO and USB.
3. **3.3 V logic only.** No 5 V Grove modules, no 5 V into an analogue input.
4. Keep total current within the Pi's 3.3 V budget. The rough loads here are a
   few milliamps per Grove module; the relay and servo are deliberately omitted.
5. Do not use the UART socket for sensors while the serial console is enabled —
   GPIO14/15 are occupied by it.
6. Hardware PWM0 is available on both GPIO12 and GPIO18. Our buzzer uses
   **software PWM** on GPIO18 (`gpiozero`), so there is no conflict with the
   free PWM socket on GPIO12.
7. Battery/portable power, the enclosure and the RTC are **#31**, not this
   wiring plan. Do not add a power bank until the enclosure is designed.

## 7. Assembly checklist

1. [ ] Pi powered off, USB-C disconnected.
2. [ ] Seat the Grove Base Hat squarely on the 40-pin header; check that no pin
       is bent and that the board lies flat.
3. [ ] Plug the modules into the ports from §3, one at a time, with the keyed
       connectors the right way round.
4. [ ] Leave `A4`, `A6`, `D26`, I2C 2/3 and the PWM socket empty for now.
5. [ ] Check that no 5 V module or stray wire is connected.
6. [ ] Connect the 27 W supply and boot.
7. [ ] On the Pi: `i2cdetect -y 1` — expect `04` (or `08`) and, once the LCD is
       plugged in, `27` or `3E`.
8. [ ] Run the environment check and keep its output for the PR:

   ```bash
   /opt/nature-guess/venv/bin/python station/scripts/check_env.py
   ```

9. [ ] Record the observed I2C addresses and the check summary in the #5 PR.
10. [ ] Only then start the per-sensor work in #7–#11.

## 8. Block diagram

```mermaid
flowchart LR
    Pi["Raspberry Pi 5<br/>hostname pi"]

    subgraph HAT["Grove Base Hat (3.3 V)"]
        ADC["ADC controller<br/>0x04 / 0x08"]
        DIG["Digital ports<br/>D5 D16 D18 D22 D24 D26"]
        IIC["I2C bus<br/>GPIO2 / GPIO3"]
    end

    subgraph Analogue["Analogue"]
        LIGHT["Light Sensor v1.2<br/>A0 / ch0"]
        MOIST["Moisture Sensor<br/>A2 / ch1 (optional)"]
    end

    subgraph Digital["Digital"]
        BTN["Red LED Button<br/>D5: GPIO5 + GPIO6"]
        RANGER["Ultrasonic Ranger<br/>D16"]
        BUZZ["Buzzer<br/>D18"]
        TEMP["Temp & Humidity v1.2<br/>D22"]
        PIR["Mini PIR<br/>D24 (optional)"]
    end

    LCD["LCD 16x2<br/>0x27 or 0x3E"]

    LIGHT --> ADC
    MOIST --> ADC
    ADC --> Pi
    BTN --> DIG
    RANGER --> DIG
    BUZZ --> DIG
    TEMP --> DIG
    PIR --> DIG
    DIG --> Pi
    LCD --> IIC
    IIC --> Pi

    SERVO["Servo - not used (5 V)"]
    RELAY["Relay - not used (mains)"]
```

## 9. Open questions to confirm on the real hardware

| Question | How to resolve | Affects |
|---|---|---|
| LCD variant and address (`0x27` vs `0x3E`) | `i2cdetect -y 1` with the LCD plugged in | #11 |
| Is the moisture sensor an analogue module? If it is an I2C variant it does not belong on A2 | Check the module label and `i2cdetect`; move it to an I2C socket if needed | optional question |
| Does the actual HAT revision answer at `0x04` (STM32) or `0x08` (MM32)? | `i2cdetect -y 1` / `check_env.py` output | #5 evidence, §5 |
| Is the buzzer active (digital on/off) or passive (needs PWM)? | Part number / a short beep test on GPIO18 | #10 |
| Is the mini PIR rated for 3.3 V logic? | Module label / datasheet before plugging into D24 | optional question |
| Are both SIG wires of the Red LED Button available on this HAT's `D5`? | Test LED and button separately on GPIO5 / GPIO6 | #10, #11 |

Update this table (and §3) when a question is answered — this document is the
single source of truth.

## References

- [Grove Base Hat for Raspberry Pi](https://wiki.seeedstudio.com/Grove_Base_Hat_for_Raspberry_Pi/)
- [Grove LED Button](https://wiki.seeedstudio.com/Grove-LED_Button/)
- [Grove Light Sensor](https://wiki.seeedstudio.com/Grove-Light_Sensor/)
- [Grove Temperature & Humidity Sensor (DHT11)](https://wiki.seeedstudio.com/Grove-TemperatureAndHumidity_Sensor/)
- [Grove Ultrasonic Ranger](https://wiki.seeedstudio.com/Grove-Ultrasonic_Ranger/)
- [Raspberry Pi 5 pinout](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
- Host setup: [`raspberry-pi-setup.md`](raspberry-pi-setup.md)
