# Sprint Review 2 — 3 December 2026

**5 minutes per group, no slides:** show the working system, the repository and
the project board. Checkpoint: partial functionality working, with at least one
complete flow from sensor to storage and visualisation, **shown live**.

Issue: [#32](https://github.com/Mirenlepee/IoT_Final_Project/issues/32).

## Before the review

**The demo runs on the Raspberry Pi.** Follow
[Demo on the Raspberry Pi](../README.md#demo-on-the-raspberry-pi): prepare and
rehearse it the day before, start it at least 15 minutes before the review.

Terminals on screen: the station (terminal 2) and the MQTT messages.

Open these tabs, in this order:

1. [Project board](https://github.com/users/Mirenlepee/projects/2), view *Sprint backlog*
2. Grafana: `http://pi.local:3000/d/nature-guess?from=now-15m&to=now&refresh=10s` (log in first, see the [README](../README.md#4-open-it-from-the-laptop-and-the-phone))
3. Web UI: `http://pi.local:8000/`
4. API documentation: `http://pi.local:8000/docs`
5. [Pull requests](https://github.com/Mirenlepee/IoT_Final_Project/pulls?q=is%3Apr) and [Actions](https://github.com/Mirenlepee/IoT_Final_Project/actions)

Check: `http://pi.local:8000/health` says `ok`, and one test round shows real
values (not "No reading this time").

## Demo script (5:00)

| Time | Show | Say |
|------|------|-----|
| 0:00–0:30 | Board | Nature Guess: you guess what the station measures in a park, then see the real value. Sprint 2 goal: one complete flow, end to end |
| 0:30–1:00 | Terminal 2 and terminal 4 | The daemon samples light, temperature, humidity and distance on the Pi and publishes JSON over MQTT (`"simulated": false`) |
| 1:00–2:00 | Grafana, **cover the light sensor** | Telegraf writes each message to InfluxDB. The light curve drops, and after about 10 s the LED turns on and the buzzer beeps. Uncover it before playing |
| 2:00–3:30 | Web UI, **Easy** level (3 questions) | The guess goes to the API, which asks the station for a fresh measurement over MQTT, scores it and shows the walk verdict. Finish on the leaderboard position |
| 3:30–4:15 | `/docs`, Actions, a pull request | REST API documented with OpenAPI; lint and tests run on every pull request |
| 4:15–5:00 | Board, Sprint 3 milestone | What is left for the MVP and what is cut |

Rehearse it twice with a timer. If time runs short, play only the first question
and skip `/docs`.

## If something fails

See the table at the end of the
[demo instructions](../README.md#demo-on-the-raspberry-pi). If the Pi cannot be
used at all, the same chain runs on a laptop with `--mode simulated`; say so.

## Sprint 2 status (updated 3 December)

| Area | Issues | State |
|------|--------|-------|
| Station and MQTT | #16, #17, #22, #31 | Closed; the fixes to run on the real sensors are merged ([#82](https://github.com/Mirenlepee/IoT_Final_Project/pull/82)), a game ran on the Pi with the real sensors on 3 December. The battery part of #31 was not done |
| Storage and visualisation | #18, #19, #20 | Closed |
| API, database, game logic, conditions | #21, #23–#27, #30 | Closed; several players at once fixed ([#80](https://github.com/Mirenlepee/IoT_Final_Project/pull/80)) |
| CI | #29 | Closed |
| Web UI | #28 | Closed: works against the API ([#79](https://github.com/Mirenlepee/IoT_Final_Project/pull/79)); first game played from a phone against the Pi on 3 December |
| This review | #32 | Closed |

Checked on 2 December on a laptop: station → MQTT → InfluxDB → Grafana, and
whole games at the three levels from the web UI against the API, with simulated
sensors and with the hardware drivers on fake electronics. On 3 December a game
was played from a phone against the Raspberry Pi with the real sensors.

## Retrospective (draft, to agree as a team)

**Went well**

- Writing the [API contract](api-contract.md) first let the UI be built before
  the API existed. When they met, one difference showed up (the `unknown` walk
  verdict).
- The simulated mode makes the whole chain runnable on any laptop.
- CI runs lint and tests on every pull request.

**Did not go well**

- The backend was merged on 1 December, so the UI could only be integrated at
  the very end of the sprint.
- Pull requests are being merged without a recorded review, against
  [CONTRIBUTING](../CONTRIBUTING.md).
- The text of #27 no longer matched the design documents and stayed that way.
- Unit tests did not cover simultaneous players: playing with 12 at once on
  2 December broke games. Fixed the same day.
- The distance driver could not open its pin on a Pi, and the tests did not
  notice because they use a fake sensor. Fixed on 2 December; to be confirmed
  on the Pi.

**Actions for Sprint 3**

- Small pull requests, merged as they are ready, not all at the end.
- One teammate approves before merging.
- Every change to the game is tried end to end before closing its issue.
- Run `check_env.py` on the Pi before closing a hardware issue.

## Sprint 3 plan (agreed on 3 December)

Delivery is on **11 December**. The
[backlog](product-backlog.md#moscow-and-the-mvp-cut-line) already says what goes
first: the *Could* items.

**Cut:** #38 (notifications) and #39 (edge AI).
**Only if the Musts are on track:** #34 (map), #37 (external data), #42
(accessibility), #45 (code quality, better done inside each pull request).

**Balance the work.** Open Sprint 3 issues: sararegalado 10, Mirenlepee 3,
lucasEcheverria 2, luca-mix 1, nobody 2. Suggested changes:

- #35 (game → actuators): not assigned yet; someone takes it as other work
  finishes.
- #46 (public repository): Mirenlepee, because changing visibility needs the owner.
- #45: each person for their own code.
- #47 and #50: everyone.

| When | Work |
|------|------|
| 3–4 Dec | Phone round (#28, done on 3 December); #35, #40 (start at boot), #33 (leaderboard and history) |
| 5–7 Dec | #36 (analytics), #43 (OpenAPI); then the *Should* items |
| 7–8 Dec | #41 field test: not done, there is no battery to power the station outdoors |
| 9 Dec | #47 bug bash; #44 README and wiki; #46 |
| 10 Dec | #48 release `v1.0`; #49 ALUD submission |
| 11 Dec | Margin only |

**Not in any issue yet:**

- Measure how long the daemon takes to answer with the real sensors (the game
  waits 3 s).
- The daemon answers one measurement at a time: with several guesses at once,
  the later ones could be void.
- A guess sent just as the 15 minutes end can get a generic `conflict` instead
  of `session_expired`.
- The [backlog](product-backlog.md) still lists #11 (LCD and buttons), which was
  deleted.
- Run the mock parity check (`frontend/tests/check_mock_parity.py`) in CI.
- The assignment names digital, analogue **and I2C** sensors. Today the I2C bus
  only carries the Base HAT converter, and the LCD is optional: ask the
  instructor whether that is enough.
