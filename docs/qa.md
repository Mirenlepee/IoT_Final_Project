# End-to-end QA and bug bash

Checklist, results and known problems for release `v1.0`. Issue:
[#47](https://github.com/Mirenlepee/IoT_Final_Project/issues/47).

Three kinds of tests exist, and they find different problems:

| Kind | Where | Who | Covers |
|------|-------|-----|--------|
| **Automatic** | CI and your computer | Everyone, on every push | Rules, API, UI mock, lint (no hardware) |
| **Laptop, simulated sensors** | Your computer, the whole stack in Docker | Anyone, in 10 minutes | The whole chain with a simulated station |
| **Station and phones** | The Raspberry Pi and real phones | The team, in person | Real sensors, LED and buzzer, boot, real iOS and Android |

The first two are done and recorded below. **The third one cannot be done without the
hardware and is still open** (see [what is left](#5-what-is-left-before-v10)).

## 1. Automatic checks

```bash
ruff check .                                   # lint
python -m pytest backend station/tests         # 375 backend + 130 station tests
python frontend/tests/check_mock_parity.py     # the UI's mock answers like the real API
```

## 2. The laptop run (simulated sensors), step by step

This is also the way to repeat the QA after a change. Needs the setup of the
[README, quickstart B](../README.md#b-the-whole-system-on-a-laptop-with-simulated-sensors).

```bash
docker compose -f deploy/docker-compose.yml up -d mosquitto influxdb telegraf grafana
python -m station.daemon.mqtt_daemon --mode simulated                       # own terminal
cd backend && GAME_DB_PATH=data/game.db python -m storage.init_db && uvicorn app.main:app --no-access-log   # own terminal
python backend/scripts/smoke_test.py                                        # 10 checks, about 5 s
```

[`smoke_test.py`](../backend/scripts/smoke_test.py) plays like a phone does, over HTTP:
health, fresh readings in all four sensors, history in InfluxDB, the verdict, a whole
game with a fresh measurement per round, the official forecast and air quality (they may be empty without internet), leaderboard, "My games", the map's spots and
the daily report. It exits with 1 if anything fails, and `--expect-real` also fails if
the station publishes simulated values. **Run it on the Pi before the demo.**

## 3. Checklist

Legend: ✅ passed · ❌ failed (see the [bug list](#4-bugs-and-risks)) · ☐ not done yet.
*Laptop* is the run of 6 December 2026 (Chrome, with the phone sizes emulated).
*iOS* and *Android* mean a real phone.

### Flow from the issue: boot → Grafana → round on the phone → leaderboard → alerts → map

| # | Step | Expected | Laptop | Pi | iOS | Android |
|---|------|----------|:------:|:--:|:---:|:-------:|
| 1 | Power the Pi on, wait for the services | `GET /health` says `ok` for database, InfluxDB, MQTT and station, with no one logged in | n/a | ☐ | | |
| 2 | Telemetry reaches InfluxDB | Each message has `"simulated": false` and `ok` for the four values | ✅ (simulated) | ☐ | | |
| 3 | Grafana shows the live dashboard | Temperature, humidity, light and distance move every 10 s | ✅ | ☐ | | |
| 4 | Grafana shows the Pi's health | CPU temperature, load, memory and disk have values | ❌ CPU and memory say "No data" on a Mac (they come from the Pi) | ☐ | | |
| 5 | Open the game from the phone | `http://pi.local:8000/` loads, no mock strip | ✅ | ☐ | ☐ | ☐ |
| 6 | Play a whole game (Normal, 4 rounds) | Each reveal shows the real value and the points, no "No reading" | ✅ | ☐ | ☐ | ☐ |
| 7 | Reload in the middle of a game | The game resumes at the same question | ✅ | ☐ | ☐ | ☐ |
| 8 | Leaderboard | The player is on it, with the right total | ✅ | ☐ | ☐ | ☐ |
| 9 | My games | The finished game is listed | ✅ | ☐ | ☐ | ☐ |
| 10 | **Alerts:** cover the light sensor with a hand | After two readings (10 to 20 s) the LED turns on and the buzzer beeps twice (notifications by message were cut) | n/a | ☐ | | |
| 11 | Uncover it | After six good readings in a row (30 to 60 s) the LED goes off | n/a | ☐ | | |
| 11b | **Game feedback:** play a round on the phone and watch the station | For 3 s after each guess: a Nature Whisperer blinks fast and beeps three times, a hit stays on and beeps once, a miss blinks slowly and is silent; then the LED shows the conditions again | ✅ (simulated outputs, real broker) | ☐ | | |
| 12 | Map of spots | Five spots, the station's one says "The station is here" with a verdict, the others "No data right now" | ✅ | ☐ | ☐ | ☐ |
| 13 | Map without internet (phone on the Pi's hotspot) | Markers and list still work, a note says the background is not loading | ✅ (offline in the browser) | ☐ | ☐ | ☐ |
| 14 | **Outside right now:** open the map with the Pi on a network with internet | The station's card shows the forecast next to the station's own temperature and humidity, the UV index and the air quality with its station and time, and the sources (Open-Meteo, Open Data Euskadi) | ✅ (real services, simulated station: forecast and air quality, no comparison) | ☐ | ☐ | ☐ |
| 14b | The same with no internet (`EXTERNAL_DATA=1`, cable out) | The block is not shown, no error anywhere, and a game still plays | ✅ (every request refused: `/api/external` answers 200 with nothing in 25 ms) | ☐ | ☐ | ☐ |

### Failures: does it degrade, or does it break?

All done on the laptop on 6 December 2026, by stopping that part and playing.

| # | Failure | Result |
|---|---------|--------|
| F1 | **Station off** | `/health` says `degraded`, station `down`. The round says "No reading this time. No points, and your streak is safe" and the game goes on ✅ |
| F2 | **InfluxDB off** | `/api/readings`, `/api/conditions` and the report answer `503 readings_unavailable`. The game still works with the real value from MQTT, and says "Walk conditions are not available right now". `/api/spots` answers with `readings_available: false` and every spot "No data" ✅ |
| F3 | **Mosquitto off** | `/health` says MQTT `down`. The game uses the newest InfluxDB reading if it is at most 60 s old (documented), so a round can still count with slightly older data ✅ |
| F4 | **Many players at once** | 3, 8, 20 and 40 simultaneous guesses: no errors and no void rounds with the simulated station. **Not valid for the real sensors**, see R1 |
| F5 | **A service restarts** | Restarting Mosquitto while the station runs: the daemon and the API reconnect by themselves and `/health` goes back to `ok` within seconds. After restarting InfluxDB, Telegraf keeps writing and the smoke test passes ✅ |
| F6 | **A clean computer** | The README's quickstart B, followed in an empty folder with a new virtual environment: the daemon connects, `init_db` creates the database with a relative path, and the API passes the smoke test ✅ |

### On the phone: usability

Done with emulated iPhone and Android sizes (390 × 844 and 360 × 740, touch, mobile
user agent), playing a complete game on each, with no console errors and no failed
requests. Real devices are still to do (steps 5–9 and 12–13 above). The accessibility
audit (axe, Lighthouse 100, keyboard, 320 px, 44 px targets) is in the
[frontend README](../frontend/README.md#accessibility).

## 4. Bugs and risks

| Id | What | Severity | Where | State |
|----|------|----------|-------|-------|
| B1 | **InfluxDB was published on every network interface** of the Pi, with the token as the only protection, while the architecture says "localhost". Anyone on the demo hotspot could read and write the readings | Medium | `deploy/docker-compose.yml` | **Fixed here** (`127.0.0.1:8086`), checked: the stack, Grafana and the API still work and the LAN address is refused |
| B2 | `trend_per_hour` extrapolated from any window: with 16 s of data it said −407 °C/h and −105 644 lux/h | Low | `backend/app/analytics.py` (#36) | **Fixed** in [#99](https://github.com/Mirenlepee/IoT_Final_Project/pull/99): it is `null` while the readings cover less than 30 minutes |
| B3 | The Grafana panels named every series with all its labels (`temperature {device="…", location="…", …}`) | Low (cosmetic) | `deploy/grafana/dashboards/nature-guess.json` (#19) | **Fixed** in [#100](https://github.com/Mirenlepee/IoT_Final_Project/pull/100): short names with the station. The *Station* and *Location* filters already existed |
| B4 | The game did not drive the LED and buzzer: the API published `cmd/feedback` but the daemon did not listen to it | Medium (a *Must*) | #35 | **Fixed** by the #35 pull request: the daemon subscribes and shows a pattern for 3 s. Tested with simulated outputs, gpiozero mock pins and the real broker; **not yet seen on the physical LED and buzzer** (R5) |
| R1 | **Slow answers with the real temperature sensor.** The daemon takes 5 samples per sensor and the DHT driver retries with pauses of 1 s; the API gives up after 3 s and the round is void. The daemon also measures one sensor at a time. With the simulated station every answer takes under 0.1 s, so this cannot be seen on a laptop | High until measured | `station/sensors/temperature_humidity.py`, `station/daemon/mqtt_daemon.py` | **Measure on the Pi**: `smoke_test.py --expect-real` prints the slowest round. If it is above 2 s, lower `STATION_SAMPLE_COUNT` for the on-demand measurement |
| R2 | Light is not calibrated until someone runs `calibrate_light.py` with a phone light meter, so lux values are only approximate | Medium | [`station/README.md`](../station/README.md#light-calibration) | Open, needs the Pi |
| R3 | Real **iOS Safari** has not been tried (only Chrome with an emulated iPhone) | Medium | — | Open, needs a phone |
| R4 | Pi health panels (CPU temperature, memory) cannot be verified off the Pi | Low | — | Open, needs the Pi |
| R5 | The three game feedback patterns (fast blink and three beeps, steady and one beep, slow blink) have not been seen on the real LED and buzzer. Whether the buzzer is active or passive is still an open point of [hardware](hardware.md), and `beep_thrice` is 0.1 s on and 0.1 s off | Medium | `station/rules/feedback.py` (#35) | Open, needs the Pi: play a round of each kind |
| R6 | The forecast and the air quality were only tried from a laptop with internet. On the Pi they need an uplink: the station's own hotspot has none, so the block is simply missing there (by design). Whether the Pi reaches the services from the campus network, and how long a failing DNS takes there, is not known | Low | `backend/app/external_data.py` (#37) | Open, needs the Pi on the demo network. `smoke_test.py` prints which blocks answered |

Blocking bugs known today: **none that is certain to block**, but R1 and R5 can become
blocking and must be settled before the freeze.

## 5. What is left before v1.0

Everything in the *Pi*, *iOS* and *Android* columns, and the risks R1–R4. A suggested
split so that everyone tests what they did not build:

| Tester | Tests | Because they did not build it |
|--------|-------|-------------------------------|
| Miren | Game on the phone (steps 5–9), the map | The UI and the game are not hers |
| Lucas | Boot, sensors, LED and buzzer (steps 1, 10, 11) and R1 | The station is not his |
| Luca | Grafana, the API from a laptop (`/docs`), the leaderboard | The back end and the dashboards are not hers |
| Sara | The README steps again on the Pi, the smoke test, the iPhone | — |

*(This split is a proposal; change it as the team prefers.)*

## 6. How to report a bug

Open an issue with the label `bug`, and say: what you did, what you expected, what
happened, the device and browser, and the `request_id` of the error if the screen shows
one (it is also in the API log). Mark it blocking if the demo cannot be given with it.
