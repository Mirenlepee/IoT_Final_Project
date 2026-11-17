# Actuator rules

"If the conditions are X, then trigger the actuators": how the station turns
the walk-conditions verdict ([conditions.md](conditions.md), #21) into the LED
and the buzzer. Issue: [#22](https://github.com/Mirenlepee/IoT_Final_Project/issues/22).

Code: [`station/rules/`](../station/rules/) · Tests:
[`station/tests/`](../station/tests/) · Demo:
[`station/scripts/rules_demo.py`](../station/scripts/rules_demo.py).

## Pending dependencies

> **This feature is complete and tested, but not wired into the station yet.**
> It depends on issues that are not done. Every place that has to change is
> marked in the code with **`DEPENDENCY(#N)`**. Find them with:
>
> ```bash
> git grep -n "DEPENDENCY(#"
> ```

| Issue | What is missing | Hook point | What to do when it is done |
|-------|-----------------|------------|-----------------------------|
| **#17** Sensor daemon | The daemon does not exist, so nothing calls the rules yet | [`station/rules/hook.py`](../station/rules/hook.py) → `ConditionsRules` | At start-up: `conditions_rules = ConditionsRules.for_station(simulated=...)`. After every reading: `conditions_rules.on_reading(reading)`. That is all |
| **#14** Sensor abstraction | No real readings yet | `rules_demo.py` feeds scripted readings | Nothing in `rules/`: the daemon passes the readings of #14. Then check the Definition of Done on the Pi (see below) |
| **#10** LED and buzzer drivers | No drivers in `station/actuators/` yet; it is not known whether the buzzer is active or passive | [`station/rules/outputs.py`](../station/rules/outputs.py) → `GpioActuators` | Make `GpioActuators` call the #10 drivers instead of opening GPIO5/GPIO18 itself. Use `TonalBuzzer` if the buzzer is passive |
| **#17 / #40** Deployment | The backend (where `classify` lives, #21) is not installed in the station's venv | `hook.py` → `_import_classify()` adds `backend/` to `sys.path` | `pip install -e backend` in `/opt/nature-guess/venv` and delete the fallback |
| **#35** Game feedback | While a round is revealed, the game must have priority over the conditions signal | `hook.py` → `on_reading()` | Add `pause()`/`resume()` to `RuleEngine` and skip updates while paused. On resume, re-apply the active rule's LED |
| **#37** External data | The air-quality index and the UV forecast are not passed to `classify` | `hook.py` → `on_reading()` | Pass `air_quality=` and `uv_index=` when the station has them |

**Merge order:** this branch is built on top of #21 (`feature/21-walk-conditions`),
because the rules use its `classify()`. Merge #21 first.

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
# Tests (laptop, no hardware: the GPIO code runs on gpiozero's mock pins)
cd station
python -m venv .venv
.venv/Scripts/activate            # Windows; Linux/macOS: source .venv/bin/activate
pip install pytest gpiozero
pytest

# Demo with simulated LED and buzzer (from the repository root)
python station/scripts/rules_demo.py

# Demo on the Pi with the real LED and buzzer
/opt/nature-guess/venv/bin/python station/scripts/rules_demo.py --gpio
```

The demo plays a scripted scenario: daylight, light sensor covered, uncovered,
temperature sensor warmed up, cooled down. With `--gpio`, the LED and the
buzzer react as in the table above.

## Definition of Done: check on the Pi

**Pending #14 and #17** (see the table above). Once the daemon calls
`on_reading()` with real readings:

1. Start the daemon on the Pi. In good conditions the LED is off.
2. **Cover the light sensor** with a hand. After about 20 s the LED turns on
   and the buzzer beeps twice. The log shows `rule poor triggered ... dark_poor`.
3. Uncover it. After about 60 s the LED turns off.
4. **Warm the temperature sensor** (hold it in your fingers or blow warm air)
   above 30 °C. The LED turns on. The beep is skipped if less than 10 minutes
   have passed since the previous one, and the log says `cooldown`.
5. Paste the log lines in the pull request that wires the daemon.
