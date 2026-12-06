# Actuator rules

"If the conditions are X, then trigger the actuators": how the station turns
the walk-conditions verdict ([conditions.md](conditions.md), #21) into the LED
and the buzzer. Issue: [#22](https://github.com/Mirenlepee/IoT_Final_Project/issues/22).

Code: [`station/rules/`](../station/rules/) · Tests:
[`station/tests/`](../station/tests/) · Demo:
[`station/scripts/rules_demo.py`](../station/scripts/rules_demo.py).

## Pending dependencies

> The rules run inside the station daemon (#17) on every reading: covering the
> light sensor or warming the temperature sensor drives the LED and the buzzer.
> A few improvements depend on issues that are not done. Every place that has
> to change is marked in the code with **`DEPENDENCY(#N)`**:
>
> ```bash
> git grep -n "DEPENDENCY(#"
> ```

| Issue | What is missing | Hook point | What to do when it is done |
|-------|-----------------|------------|-----------------------------|
| **#10** LED and buzzer drivers | No drivers in `station/actuators/` yet; it is not known whether the buzzer is active or passive | [`station/rules/outputs.py`](../station/rules/outputs.py) → `GpioActuators` | Make `GpioActuators` call the #10 drivers instead of opening GPIO5/GPIO18 itself. Use `TonalBuzzer` if the buzzer is passive |
| **#37** External data | The air-quality index and the UV forecast are not passed to `classify` | `hook.py` → `on_reading()` | Pass `air_quality=` and `uv_index=` when the station has them |

Deployment (#40) is not on the list any more: the service runs from the checkout
and does not install the backend as a package, so `_import_classify()` in
[`hook.py`](../station/rules/hook.py), which adds `backend/` to `sys.path`, is how
`classify` is found on the Pi. It is a deliberate fallback, not a loose end.

### In the daemon

`station/daemon/mqtt_daemon.py` builds one `ConditionsRules` at start-up and
calls it after publishing each telemetry reading:

- `STATION_RULES=0` turns the rules off (default on).
- With `STATION_SENSOR_MODE=simulated` the outputs are simulated and only
  logged. On the Pi they are the real GPIO pins; if those cannot be opened
  (missing library, pin in use) the rules keep running with simulated outputs
  and a warning in the log.
- A failure in the rules is logged and never stops the telemetry.

## Game feedback (#35)

The same LED and buzzer also react to the player's round. After every guess the API
publishes `nature-guess/v1/{station}/cmd/feedback {"result": ...}` and the daemon
([`feedback.py`](../station/rules/feedback.py)) shows a pattern for 3 seconds:

| Result | LED (D5) | Buzzer (D18) |
|--------|----------|--------------|
| `whisperer` (base score 90 or more) | Blinks fast | Three short beeps |
| `hit` (50 to 89) | Steady | One beep |
| `miss` (below 50) | Blinks slowly | — |
| `void` (no reading) | Unchanged | — |
| `idle` | Ends the pattern at once | — |

The station has one red LED, so the patterns differ in movement and sound. The game has
**priority**: while a pattern is shown the conditions are ignored (`RuleEngine.override`),
and afterwards the LED goes back to what the active rule says (`release`), with the
confirmation counters started again. A new result replaces the one being shown. The buzzer
is **not** subject to the 10-minute cooldown, which belongs to the conditions: one short
beep per round is the point.

Settings: `STATION_FEEDBACK=0` turns it off (the daemon then does not subscribe to the
topic), and `STATION_FEEDBACK_SECONDS` is how long the pattern lasts (3). It needs the rules
(`STATION_RULES=1`), since they own the LED and the buzzer. The LCD of issue #35 is not in
the station: `cmd/display` stays reserved.

## How it works

```text
reading (every 10 s, #17)
   │
   ▼
classify(reading)  ──►  verdict: level + reason codes      (#21)
   │
   ▼
RuleEngine.update(level, reasons)
   ├─ first matching rule wins
   ├─ hysteresis: change only after N equal readings in a row
   └─ on change: set LED, play the rule's sound (with cooldown), log it
   │
   ▼
Actuators: GpioActuators (Pi) or RecordingActuators (simulated / tests)
```

### Rules

The rules are a plain list of dicts (`DEFAULT_RULES_CONFIG` in
[`engine.py`](../station/rules/engine.py)), so they can also be loaded from a
JSON file. **The first matching rule wins**, and a rule higher in the list is
considered more important.

| Rule | When | LED (D5) | Sound on entering (D18) |
|------|------|----------|-------------------------|
| `poor` | level is poor | On | `beep_twice` |
| `fair` | level is fair | Slow blink (1 s on, 1 s off) | — |
| `good` | level is good | Off | — |
| `unknown` | no data | Off | — |

The issue suggested "good → green LED", but the station has **only one red
LED** (the LED Button) and a buzzer ([hardware](hardware.md)). That is why
good means LED off, and fair and poor use blinking and steady light.

A rule can also match a reason code instead of a level, for example a special
signal when it gets dark:

```python
{"name": "dark", "reason": "dark_poor", "led": "blink_fast", "on_enter": ["beep_long"]}
```

A rule with an unknown level, LED mode or sound fails **when the rules are
loaded**, not in the park.

Available LED modes: `off`, `on`, `blink_slow`, `blink_fast`. Available
sounds: `beep_once`, `beep_twice`, `beep_long`.

### Hysteresis and cooldown

| Setting | Default | With a reading every 10 s |
|---------|---------|---------------------------|
| `confirm_worse`: equal readings in a row to switch to a more important rule | 2 | Reacts after 20 s |
| `confirm_better`: equal readings in a row to switch to a less important rule | 6 | Calms down after 60 s |
| `sound_cooldown_s`: minimum time between two plays of the same sound | 600 s | At most one beep every 10 min |

A value that hovers around a threshold (good, fair, good, fair…) never confirms
a change, so the LED does not flap. Getting worse is shown quickly, and getting
better needs the conditions to stay good for a while. The sound cooldown keeps
the buzzer from annoying people nearby. The LED always follows the rule, even
when the sound is skipped.

The first reading after start-up is applied at once.

### Non-blocking and logging

- `update()` never sleeps. gpiozero runs blinking and beeping in background
  threads, so the daemon loop is never held up.
- An actuator error (e.g. the buzzer unplugged) is logged with its traceback,
  and the engine and the daemon keep going.
- Every change of rule is logged on the `station.rules` logger:

  ```text
  15:09:11 station.rules: rule poor triggered (from good; level=poor, reasons=dark_poor): LED on, sounds beep_twice
  15:09:11 station.rules: rule poor triggered (from good; level=poor, reasons=hot_poor): LED on, sounds - (cooldown: beep_twice)
  ```

## Running it

```bash
# Tests, from the repository root (laptop, no hardware: the GPIO code runs on
# gpiozero's mock pins). requirements-ci.txt has everything, gpiozero included.
pip install -r requirements-ci.txt
python -m pytest station/tests

# Demo with simulated LED and buzzer (from the repository root)
python station/scripts/rules_demo.py

# Demo on the Pi with the real LED and buzzer
/opt/nature-guess/venv/bin/python station/scripts/rules_demo.py --gpio
```

The demo plays a scripted scenario: daylight, light sensor covered, uncovered,
temperature sensor warmed up, cooled down. With `--gpio`, the LED and the
buzzer react as in the table above.

## Definition of Done: check on the Pi

With the hardware wired as in [hardware.md](hardware.md):

1. Start the daemon on the Pi
   (`/opt/nature-guess/venv/bin/python -m station.daemon.mqtt_daemon`, see
   `station/README.md`). In good conditions the LED is off.
2. **Cover the light sensor** with a hand. After about 20 s the LED turns on
   and the buzzer beeps twice. The log shows `rule poor triggered ... dark_poor`.
3. Uncover it. After about 60 s the LED turns off.
4. **Warm the temperature sensor** (hold it in your fingers or blow warm air)
   above 30 °C. The LED turns on. The beep is skipped if less than 10 minutes
   have passed since the previous one, and the log says `cooldown`.
5. Paste the log lines in the pull request.
