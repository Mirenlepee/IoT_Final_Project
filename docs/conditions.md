# Walk conditions

How the station turns its readings into a simple verdict for a visitor:
**good**, **fair** or **poor** conditions for a walk, with the reasons. Issue:
[#21](https://github.com/Mirenlepee/IoT_Final_Project/issues/21) · User story
US-03.

The implementation is the pure function `classify()` in
[`backend/conditions/classify.py`](../backend/conditions/classify.py), covered by
[`backend/tests/test_conditions.py`](../backend/tests/test_conditions.py). The
thresholds below and the `THRESHOLDS` table in the code must always match:
change both in the same pull request.

## Thresholds per factor

Every band **includes its lower edge** and excludes its upper edge (the same
convention as Grafana thresholds). For example, 12.0 °C is good, and 11.9 °C is
fair.

| Factor | Source | Poor | Fair | **Good** | Fair | Poor |
|--------|--------|------|------|----------|------|------|
| Temperature (°C) | Station | < 5 | 5 – 12 | **12 – 24** | 24 – 30 | ≥ 30 |
| Humidity (% RH) | Station | < 20 | 20 – 30 | **30 – 80** | 80 – 95 | ≥ 95 |
| Light (lux) | Station | < 100 | 100 – 1 000 | **≥ 1 000** | — | — |
| UV index | Open-Meteo (optional) | — | — | **< 6** | 6 – 8 | ≥ 8 |
| Air quality | Open Data Euskadi (optional) | Malo and worse | Regular | **Muy buena, Buena** | — | — |

**Why these numbers:**

- **Temperature.** Between 12 and 24 °C a walk is comfortable with normal
  clothes. Below 5 °C or from 30 °C on, a walk needs preparation (cold-weather
  clothes, or shade and water), so the verdict is poor. The bands are wide
  because the station measures the air temperature, not the felt temperature
  (wind, sun).
- **Humidity.** In Bilbao 70–85 % is normal, so "good" goes up to 80 % to avoid
  a verdict that is always fair. From 95 % on, fog or rain is very likely. Below
  30 % the air is uncomfortably dry, which is rare here.
- **Light.** About 1 000 lux is an overcast day. Between 100 and 1 000 lux it is
  dusk or deep shade. Below 100 lux it is getting dark and a walk in a park is
  no longer advisable. Bright sun (up to 100 000 lux) is not a problem in
  itself: the UV index covers the risk of sun.
- **UV index.** It follows the WHO scale. 6–7 is "high" (sun protection
  needed) and 8 or more is "very high" (avoid the midday sun).
- **Air quality.** The labels come from the official index of the nearest
  station (see [external data](external-data.md)). In 2026 the Bilbao stations
  only showed *Muy buena*, *Buena*, *Regular* and once *Malo*. The other labels
  of the official scale (*Mala*, *Muy desfavorable*, …) are mapped by meaning,
  so a new label does not break the verdict. *Sin datos* or an unknown label
  counts as missing data.
- **Distance** is not a weather condition and does not affect the verdict.

## Combined verdict

1. Each factor with data gets its level from the table.
2. **Hot and humid:** temperature ≥ 27 °C **and** humidity ≥ 70 % is **poor**
   ("it is hot and humid"), although each value alone would only be fair.
3. The verdict is the **worst level** of all the factors ("worst wins"). Two
   fair factors stay fair. A single explanation such as "it is getting dark"
   is easier to understand than a score.
4. Factors without data (sensor `null`, external source down or *Sin datos*)
   are listed as `missing` and ignored. If no factor has data, the verdict is
   **unknown**.

Every factor that is not good gives a **reason**, with the poor ones first.
Each reason has a stable `code` (`cold_fair`, `hot_poor`, `humid_poor`,
`dark_poor`, `uv_fair`, `muggy_poor`, `air_quality_fair`, …), so the UI can
translate it and the actuator rules can react to it without parsing text.

### Examples

| Temperature | Humidity | Light | UV | Air quality | Verdict | Reasons |
|-------------|----------|-------|----|-------------|---------|---------|
| 18 °C | 60 % | 20 000 lux | — | — | **good** | — |
| 8 °C | 60 % | 50 lux | — | — | **poor** | dark_poor, cold_fair |
| 10 °C | 85 % | 20 000 lux | — | — | **fair** | cold_fair, humid_fair |
| 27 °C | 70 % | 20 000 lux | — | — | **poor** | muggy_poor, hot_fair |
| 18 °C | 60 % | 20 000 lux | 6.5 | Buena | **fair** | uv_fair |
| 18 °C | `null` | 50 lux | — | Sin datos | **poor** | dark_poor (missing: humidity, air_quality) |
| `null` | `null` | `null` | — | — | **unknown** | — |

## Using it

### API (#26)

```python
from conditions import classify

verdict = classify(reading, air_quality="Buena", uv_index=2.1)
verdict.to_dict()
# {"level": "good", "reasons": [], "missing": []}
```

`reading` can be a whole [sensor reading](schemas/sensor-reading.schema.json)
or just its `values` object. The conditions endpoint returns `to_dict()`.

### Grafana (#19)

`grafana_thresholds("temperature")` returns the `thresholds` block of a Grafana
panel built from the same table, so the dashboard colours always match the
verdict:

```json
{"mode": "absolute", "steps": [
  {"color": "red", "value": null}, {"color": "yellow", "value": 5},
  {"color": "green", "value": 12}, {"color": "yellow", "value": 24},
  {"color": "red", "value": 30}]}
```

A test checks that the colours and the verdict agree at every edge.

### Actuator rules (#22)

Implemented in [actuator-rules.md](actuator-rules.md), with hysteresis and a
sound cooldown. The station has one **red LED** (in the LED button) and a
**buzzer** (see `docs/hardware.md`), so the verdict uses few signals:

| Verdict | LED | Buzzer |
|---------|-----|--------|
| Good | Off | — |
| Fair | Slow blink | — |
| Poor | On | Two short beeps **when the verdict changes to poor**, never repeated, so it does not annoy people nearby |
| Unknown | Off | — |

The game feedback (#35) has priority over this signal: for 3 seconds after each guess the
LED and the buzzer show how the round went, and then the conditions again
([actuator rules](actuator-rules.md#game-feedback-35)).

## Open points

- Review the thresholds with the real readings of the first outdoor sessions
  (the light sensor inside the enclosure may read lower than in open air, #7, #31).
- **Decided in #37: the UV and air-quality inputs are not passed to `classify()` in the
  product.** `/api/conditions`, the map and the LED rules judge the station's sensors only, so the
  verdict on the phone, on the map and on the LED is always the same. The official data
  are shown next to it (`GET /api/external`). `classify()` already accepts both, so
  changing this is one call in `app/routers/readings.py` plus the same rule in the
  station's actuator rules.
