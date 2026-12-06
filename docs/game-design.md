# Game design

Rules of **Geo-Adventure "Nature Guess"**: the questions, how a guess is scored,
bonuses and streaks, difficulty levels, the flow of a session and the
leaderboard. These rules are the specification for the game-logic module
([#23](https://github.com/Mirenlepee/IoT_Final_Project/issues/23)), the game API
([#27](https://github.com/Mirenlepee/IoT_Final_Project/issues/27)) and the web UI
([#28](https://github.com/Mirenlepee/IoT_Final_Project/issues/28)). The
[worked examples](#worked-examples) are meant to be copied as unit tests.

Issue: [#4](https://github.com/Mirenlepee/IoT_Final_Project/issues/4) ·
User stories: US-01, US-02, US-05.

## Vocabulary

| Term        | Meaning |
|-------------|---------|
| **Round**   | One question: the player guesses one quantity, the station reveals the real value and scores the guess. |
| **Session** | A sequence of rounds played by one player, at one spot, at one difficulty level. It is the unit that goes on the leaderboard. |
| **Spot**    | The place where the station is installed (e.g. "Parque de Doña Casilda — pond"). Configured by the station keeper. |
| **Base score** | The 0–100 score of a single guess, before streak and bonus. |
| **Round points** | What the round adds to the session total: base score × streak multiplier + Nature Whisperer bonus. |

## Questions

Each question asks for one quantity measured by the station. The UI shows the
wording, the unit and an input restricted to the valid range and step.

| Quantity | Sensor | Wording | Unit | Valid input | Step |
|----------|--------|---------|------|-------------|------|
| Light | Grove light sensor, calibrated to lux ([#7](https://github.com/Mirenlepee/IoT_Final_Project/issues/7)) | *How bright is it here right now?* | lux | 0 – 100 000 | 1 |
| Temperature | Grove temperature and humidity sensor ([#8](https://github.com/Mirenlepee/IoT_Final_Project/issues/8)) | *What is the air temperature here?* | °C | −20 – 50 | 0.5 |
| Humidity | Grove temperature and humidity sensor ([#8](https://github.com/Mirenlepee/IoT_Final_Project/issues/8)) | *How humid is the air right now?* | % RH | 0 – 100 | 1 |
| Distance (object) | Grove ultrasonic ranger ([#9](https://github.com/Mirenlepee/IoT_Final_Project/issues/9)) | *How far is the object in front of the station?* | cm | 0 – 400 | 1 |
| Distance (you) | Grove ultrasonic ranger | *Stand in front of the sensor. How far away are you?* | cm | 0 – 400 | 1 |

- A guess outside the valid range or not on the step is **rejected** (the API
  answers `422`) and the player is asked again. It is never scored.
- The light range covers full sunlight, but the Grove light sensor will saturate
  well below 100 000 lux. Once the calibration in #7 is done, the valid range is
  narrowed to what the sensor can actually measure, so that no question has an
  answer the station cannot read.

### Hints (Easy level only)

| Quantity | Reference values shown to the player |
|----------|--------------------------------------|
| Light | Street at night ≈ 10 lux · Office ≈ 500 lux · Overcast day ≈ 1 000–10 000 lux · Shade on a sunny day ≈ 10 000–25 000 lux · Direct sun ≈ 100 000 lux |
| Temperature | Fridge ≈ 4 °C · Mild spring day ≈ 18 °C · Hot summer day ≈ 32 °C |
| Humidity | Dry, sunny afternoon ≈ 30 % · Typical day in Bilbao ≈ 70 % · Fog or rain ≈ 95 % |
| Distance | One adult step ≈ 70 cm · Door height ≈ 200 cm |

### The real value

- The real value is read **when the player submits the guess**, not when the
  question is shown (the player may move, and for "Distance (you)" they must be
  in place first).
- It is the **median of 5 consecutive samples** from the sensor abstraction
  ([#14](https://github.com/Mirenlepee/IoT_Final_Project/issues/14)), to filter
  out spikes, especially from the ultrasonic ranger.
- If the reading is invalid (sensor error, out of the sensor's range), the round
  is **void**: it is shown as "the station could not measure this, sorry", it
  scores nothing and it does not break the streak. The session continues with
  the next question.

## Scoring

### Base score

```text
base = round_half_up( 100 × max(0, 1 − |guess − actual| / tolerance) )
```

The tolerance is the error at which the score drops to 0. At half the tolerance
the player gets 50.

| Quantity | Tolerance (Normal) | Type |
|----------|--------------------|------|
| Temperature | 2 °C | Absolute |
| Humidity | 10 percentage points | Absolute |
| Light | 30 % of the real value, **at least 10 lux** | Relative |
| Distance | 20 cm | Absolute |

- **Light is relative** because human perception of brightness is roughly
  logarithmic: missing by 200 lux is a great guess in the sun and a terrible one
  at dusk.
- **The 10 lux floor** prevents a zero tolerance (and a division by zero) when
  the real value is 0 lux at night.
- **Rounding:** round half up (`floor(x + 0.5)`), **not** Python's built-in
  `round()`, which rounds half to even (`round(130.5) == 130`).
- These tolerances are a first proposal. They are revisited with the real data
  from the hardware tests (#7, #8, #9): if the sensor noise is a sizeable part of
  a tolerance, the tolerance is widened.

### Nature Whisperer bonus

A guess with **base score ≥ 90** is near-perfect: the player earns the title
*Nature Whisperer* for that round and **+20 points**. On Normal that means an
error of at most 0.2 °C, 1 % RH, 3 % of the real lux value or 2 cm.

The bonus is a fixed amount: the streak multiplier does not apply to it.

### Streaks

- A round is a **hit** when its base score is **≥ 50** (error of at most half the
  tolerance), and a **miss** otherwise.
- The **streak** is the number of consecutive hits in the current session,
  including the current round. A miss resets it to 0. A void round leaves it
  unchanged.
- Streaks do not carry over between sessions: every session starts at 0, so that
  every leaderboard entry is comparable.

| Streak (after this round) | Multiplier |
|---------------------------|------------|
| 0 – 2 | × 1.0 |
| 3 – 4 | × 1.2 |
| 5 or more | × 1.5 |

### Round points

```text
round_points = round_half_up(base × multiplier) + (20 if base ≥ 90 else 0)
```

The session total is the sum of its round points. The session also records the
number of Nature Whisperer rounds and the best streak, for the player's history.

## Difficulty levels

The player chooses the level when starting a session.

| Level | Tolerance factor | Rounds | Quantities asked | Hints |
|-------|------------------|--------|------------------|-------|
| **Easy** | × 1.5 | 3 | Light, temperature, distance (object) | Yes |
| **Normal** | × 1.0 | 4 | All four: light, temperature, humidity, distance (object) | No |
| **Hard** | × 0.75 | 5 | All four, then a final "Distance (you)" round | No |

- The tolerance factor multiplies the whole tolerance, including the light floor
  (Hard light tolerance = `max(0.3 × actual, 10) × 0.75`).
- **Each quantity is asked once per session.** The light, temperature and
  humidity barely change in a couple of minutes, so asking them twice would give
  away the answer after the first reveal. Distance is the only one the player can
  change, which is why Hard adds the "Distance (you)" round.
- The order of the questions is shuffled at the start of the session (in Hard
  the "Distance (you)" round is always the last one).
- Easy skips humidity because it is the least intuitive quantity for children
  and first-time players.

Maximum session totals (every round with base 100):

| Level | Maximum |
|-------|---------|
| Easy | 100 + 100 + 120 + 3 × 20 = **380** |
| Normal | 100 + 100 + 120 + 120 + 4 × 20 = **520** |
| Hard | 100 + 100 + 120 + 120 + 150 + 5 × 20 = **690** |

Harder levels have a higher ceiling but tighter tolerances, so all levels share
one leaderboard. If playtesting shows that one level dominates, the factors are
adjusted.

## Round flow

```text
start ──► question ──► guess ──► reveal ──► score ──► next ──┐
  ▲                                                          │
  │                       more questions? ◄──────────────────┘
  │                        │ yes: back to "question"
  │                        │ no:  session summary ──► leaderboard
```

1. **Start.** The player enters a nickname and chooses a level. The session is
   created at the station's current spot and the question order is drawn.
2. **Question.** The UI shows the wording, unit, valid range and (on Easy) the
   hints. There is no time limit: the game is played outdoors, often with
   children.
3. **Guess.** The player submits a value. Invalid input is rejected and asked
   again.
4. **Reveal.** The station reads the real value (median of 5 samples) and shows
   it next to the guess.
5. **Score.** Base score, hit or miss, streak, multiplier, Nature Whisperer bonus
   and round points are shown. The station gives physical feedback for 3 seconds
   ([#35](https://github.com/Mirenlepee/IoT_Final_Project/issues/35),
   [`feedback.py`](../station/rules/feedback.py)). It has one red LED and a buzzer
   ([hardware](hardware.md)), so the patterns differ in how the LED moves and in
   the sound, not in colour:

   | Result | LED (red) | Buzzer |
   |--------|-----------|--------|
   | Nature Whisperer (base ≥ 90) | Blinks fast | Three short beeps |
   | Hit (base 50 – 89) | Steady | One beep |
   | Miss (base < 50) | Blinks slowly | Silent |
   | No reading (void round) | Unchanged | Silent |

   Then the LED shows the walk conditions again ([actuator rules](actuator-rules.md)).
   The LCD that the first proposal included is not part of the station.

6. **Next.** The next question, or the session summary (total, Whisperer
   rounds, best streak, leaderboard position) after the last one.

A session that is not finished within **15 minutes** of its start is
**abandoned**: it is kept in the player's history but never reaches the
leaderboard.

## Leaderboard

### Players

- Players are identified by a **nickname only**: 3–16 characters, letters,
  digits, `_` and `-`. Nicknames are case-insensitive (`Ane` and `ane` are the
  same player).
- No personal data is asked for or stored: no real name, e-mail, age or
  location of the player (the spot is the station's location, not the
  player's).
- There are no passwords (out of scope for the MVP), so anyone can play under
  any nickname. The station keeper can delete an offensive nickname and its
  sessions.

### Rankings

| View | Scope | Period |
|------|-------|--------|
| **All-time** (default) | All spots | Since the station was installed |
| **Today** | All spots | Current calendar day, Europe/Madrid time |
| **Spot, all-time** | The station's current spot | Since the station was installed |
| **Spot, today** | The station's current spot | Current calendar day |

- Only **finished** sessions count.
- Each player appears **once per view**, with their best session in that view.
- Order: session total (descending), then number of Nature Whisperer rounds
  (descending), then the earlier finish time.
- The UI shows the top 10 and, if the player is not in it, their own position
  below.

## Worked examples

Every row can be turned directly into a unit test of the game-logic module.

### Base score of a single guess

| # | Level | Quantity | Guess | Actual | Tolerance | Error | Base score | Whisperer | Hit |
|---|-------|----------|-------|--------|-----------|-------|------------|-----------|-----|
| 1 | Normal | Temperature | 18.0 °C | 18.0 °C | 2 °C | 0 | **100** | Yes | Yes |
| 2 | Normal | Temperature | 18.5 °C | 18.3 °C | 2 °C | 0.2 | **90** | Yes (threshold) | Yes |
| 3 | Normal | Temperature | 19.0 °C | 18.0 °C | 2 °C | 1 | **50** | No | Yes (threshold) |
| 4 | Normal | Temperature | 21.0 °C | 18.0 °C | 2 °C | 3 | **0** | No | No |
| 5 | Normal | Humidity | 64 % | 65 % | 10 | 1 | **90** | Yes | Yes |
| 6 | Normal | Humidity | 60 % | 65 % | 10 | 5 | **50** | No | Yes |
| 7 | Normal | Humidity | 80 % | 65 % | 10 | 15 | **0** | No | No |
| 8 | Normal | Light | 1 100 lux | 1 000 lux | 300 lux | 100 | **67** | No | Yes |
| 9 | Normal | Light | 800 lux | 1 000 lux | 300 lux | 200 | **33** | No | No |
| 10 | Normal | Light | 30 000 lux | 20 000 lux | 6 000 lux | 10 000 | **0** | No | No |
| 11 | Normal | Light | 5 lux | 0 lux | 10 lux (floor) | 5 | **50** | No | Yes |
| 12 | Normal | Distance | 121 cm | 120 cm | 20 cm | 1 | **95** | Yes | Yes |
| 13 | Normal | Distance | 125 cm | 120 cm | 20 cm | 5 | **75** | No | Yes |
| 14 | Normal | Distance | 110 cm | 120 cm | 20 cm | 10 | **50** | No | Yes |
| 15 | Normal | Distance | 150 cm | 120 cm | 20 cm | 30 | **0** | No | No |
| 16 | Easy | Temperature | 20.0 °C | 18.0 °C | 3 °C | 2 | **33** | No | No |
| 17 | Easy | Distance | 140 cm | 120 cm | 30 cm | 20 | **33** | No | No |
| 18 | Hard | Temperature | 19.0 °C | 18.0 °C | 1.5 °C | 1 | **33** | No | No |
| 19 | Hard | Humidity | 62 % | 65 % | 7.5 | 3 | **60** | No | Yes |
| 20 | Hard | Light | 900 lux | 1 000 lux | 225 lux | 100 | **56** | No | Yes |
| 21 | Hard | Light | 3 lux | 0 lux | 7.5 lux (floor × 0.75) | 3 | **60** | No | Yes |

### A Normal session

| Round | Quantity | Guess → actual | Base | Hit | Streak | Multiplier | Bonus | Round points | Total |
|-------|----------|----------------|------|-----|--------|------------|-------|--------------|-------|
| 1 | Temperature | 19.0 → 18.0 °C | 50 | Yes | 1 | × 1.0 | 0 | 50 | 50 |
| 2 | Humidity | 64 → 65 % | 90 | Yes | 2 | × 1.0 | +20 | 110 | 160 |
| 3 | Light | 1 100 → 1 000 lux | 67 | Yes | 3 | × 1.2 | 0 | 80 (80.4) | 240 |
| 4 | Distance (object) | 150 → 120 cm | 0 | No | 0 | × 1.0 | 0 | 0 | **240** |

Session summary: total **240**, 1 Nature Whisperer round, best streak 3.

### A Hard session

| Round | Quantity | Guess → actual | Tolerance | Base | Streak | Multiplier | Bonus | Round points | Total |
|-------|----------|----------------|-----------|------|--------|------------|-------|--------------|-------|
| 1 | Temperature | 18.0 → 18.0 °C | 1.5 °C | 100 | 1 | × 1.0 | +20 | 120 | 120 |
| 2 | Humidity | 62 → 65 % | 7.5 | 60 | 2 | × 1.0 | 0 | 60 | 180 |
| 3 | Light | 900 → 1 000 lux | 225 lux | 56 | 3 | × 1.2 | 0 | 67 (67.2) | 247 |
| 4 | Distance (object) | 121 → 120 cm | 15 cm | 93 | 4 | × 1.2 | +20 | 132 (111.6 + 20) | 379 |
| 5 | Distance (you) | 52 → 50 cm | 15 cm | 87 | 5 | × 1.5 | 0 | **131** (130.5, half up) | **510** |

Session summary: total **510**, 2 Nature Whisperer rounds, best streak 5.
Round 5 checks the rounding rule: Python's `round(130.5)` would give 130.

### A void round

| Round | Quantity | Guess → actual | Base | Streak before → after | Round points |
|-------|----------|----------------|------|-----------------------|--------------|
| 2 | Distance (object) | 120 → *no valid reading* | — | 1 → 1 | 0 (void) |

## Open points

- Revisit the tolerances and the light input range with the real sensor data
  from #7, #8 and #9.
- Balance the difficulty factors and the shared leaderboard with playtesting.
  The outdoor field test ([#41](https://github.com/Mirenlepee/IoT_Final_Project/issues/41))
  is [out of the MVP](product-backlog.md#cut-on-3-december), so they have not
  been balanced with play in a park.
- Confirm the LED and buzzer feedback with the actuators available ([#10](https://github.com/Mirenlepee/IoT_Final_Project/issues/10)).
