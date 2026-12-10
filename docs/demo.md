# Final demonstration (week of 14 December)

Plan for the in-person demonstration. Issue:
[#50](https://github.com/Mirenlepee/IoT_Final_Project/issues/50).

**The format** (course brief, section 4.2): 15 minutes, **no slides**. Show the working
prototype, give a demonstration and explain how it was developed, working directly with
the system, the code and the repository. **All members take part and must be able to
answer about any part of the project.** The grade looks at originality, scope, code,
documentation, presentation and *content mastery*: the last one is why section 4 exists.

## 1. Script (15:00, with a timer)

Put a timer on screen and agree who watches it. The plan adds up to 14:30, so there is
half a minute of margin. *The names are a proposal, based on who built each part and who
has the Pi: change them as the team prefers, but keep every member in the script.*

| Time | Who | Show | Say |
|------|-----|------|-----|
| 0:00–1:30 | Sara | README and the project board | Nature Guess: a station in a park, and a game where you guess what it measures before you see it. SCRUM in three sprints, four members. What we cut on 3 December and why (no battery) |
| 1:30–4:30 | Luca | The Pi and the sensors; terminal with `check_env.py`; **cover the light sensor** | The five modules and the ports ([hardware](hardware.md)). A median of five samples per sensor. A hand over the light sensor: after two readings the LED turns on and the buzzer beeps twice |
| 4:30–7:30 | Miren | `mosquitto_sub` on the telemetry topic, then Grafana | The daemon publishes a JSON reading every 10 s (`"simulated": false`). Telegraf writes it to InfluxDB, Grafana draws it, and the Pi's own health travels the same way. At boot everything starts by itself (systemd) |
| 7:30–11:30 | Lucas | The game on the phone, a whole session, **with the station in view**; then `/docs` | The real value is measured **when the guess is sent**: the API asks the station over MQTT. Scoring, streaks and the Nature Whisperer bonus. After each guess the station shows the result on its LED and buzzer. The walk verdict. OpenAPI documentation, and the SQLite behind it |
| 11:30–13:30 | Sara | Leaderboard and the map; the repository; Actions | Plain HTML and JavaScript served from the Pi, no internet needed (ADR-4). Accessibility, the map that degrades to a list, the mock checked against the real game logic. CI on every pull request |
| 13:30–14:30 | Everyone | — | **Questions swap:** each member answers one question about a part they did not build (section 4) |

If time runs short: play only two questions of the game, and skip `/docs` and the
repository tour. If a part fails, say what is happening and use the backup plan
(section 3); do not stop the clock.

## 2. Before the day

### The day before, and again the morning of

- [ ] The Pi is in the state described in the [README](../README.md#demo-on-the-raspberry-pi): `main` at the tag `v1.0`, services installed, passwords replaced, light calibrated
- [ ] `python backend/scripts/smoke_test.py --expect-real` passes, and the slowest round is below 2 s ([QA](qa.md), R1)
- [ ] The Pi joins **a phone's hotspot** by itself. Both the laptop and the phone for the game are on the same hotspot
- [ ] **After** the smoke test (it leaves a `smoke-test` player), the game database is **new**: delete it and run `init_db`, so the leaderboard starts empty
- [ ] The three tabs and the terminals are open in the order of the script; Grafana is already logged in with the 15-minute view
- [ ] Phone: brightness at maximum, screen lock off, the game open, a nickname ready
- [ ] The instructor can open the repository (he is a collaborator) and the project board (the owner checks that he is invited to it)
- [ ] The [README](../README.md), the wiki and the release `v1.0` open for a team member who is not the owner (the repository is private, so they need to be logged in)
- [ ] A **full rehearsal with the timer**, twice. Write the times in section 5

### What to carry

| Item | Why |
|------|-----|
| Raspberry Pi 5 with the Grove Base Hat and the **27 W USB-C power supply** | A weaker supply throttles it ([hardware](hardware.md)) |
| Light sensor, temperature and humidity sensor, ultrasonic ranger, red LED button, buzzer, and their Grove cables | The five modules in use |
| A second microSD with the same system, and its reader | If the first one is corrupted |
| Laptop and charger | The demo and the code |
| A phone to play, and a second phone for the hotspot | Players use their phone; the university network may block ports |
| Ethernet cable and adapter | Network if there is no hotspot |
| Micro-HDMI cable, keyboard, mouse | To see the Pi if SSH does not work |
| Power strip, USB-C cable | More than one device to charge |
| This page and the passwords, printed | In case the laptop fails |

## 3. Backup plan

| If… | Do this |
|-----|---------|
| The university Wi-Fi blocks the ports or devices cannot see each other | Phone hotspot, or an Ethernet cable. Phones on the Pi's own hotspot have no internet: the game works and the map shows its list |
| A sensor does not read | Check its cable, run `check_env.py`, and restart the station. As a last resort, `--mode simulated`, **and say it** |
| The Pi does not boot | The second microSD. If that fails too, the whole system runs on the laptop with simulated sensors ([quickstart B](../README.md#b-the-whole-system-on-a-laptop-with-simulated-sensors)) |
| The game says "No reading this time" | The station is off or a sensor is not `ok`. Restart the station, and explain the rule: no points and the streak is safe |
| Nothing works at all | The **recorded video** of the complete run (record it after the rehearsal, 3 minutes, and keep it on the laptop and on a USB stick), then the UI with its mock (`python -m http.server 8080 --directory frontend`, `/?mock`) and the code |
| The projector or the screen sharing fails | Show it on the laptop screen, turned toward the audience, and use the screenshots in [`docs/images/`](images/) |

## 4. Questions to practise

For each question, **the member who did not build that part answers first**, and the
one who did completes the answer. Short answers are what is expected, with the file
where it lives. Add the questions the rehearsal reveals.

### Station and hardware

| Question | Short answer | Where |
|----------|--------------|-------|
| Why `gpiozero` and not `RPi.GPIO`? | The Pi 5 has a different I/O chip, and `RPi.GPIO` does not support it, so the Seeed examples do not run. We use `gpiozero` with the `lgpio` backend and `smbus2` | [setup guide](raspberry-pi-setup.md#7-why-the-pi-5-needs-different-libraries) |
| How is light measured? | A photoresistor on port A0, read by the ADC of the Base Hat over I2C (address `0x04` or `0x08`). The raw value becomes lux with a calibration against a phone light meter | [hardware](hardware.md), `station/sensors/light.py` |
| Why the median of five samples? | A single read can spike, especially the ultrasonic ranger. The median ignores the outliers | `station/daemon/mqtt_daemon.py` |
| What happens if a sensor fails? | Its status is not `ok` and its value is `null`; the reading still goes out. If the player's question needs it, the round is void | [architecture](architecture.md#sensor-reading-json) |
| Why only 3.3 V? | The Base Hat drives the Grove ports at 3.3 V. That is why the servo (5 V) and the relay (mains) are not used | [hardware](hardware.md) |
| What failed on the real Pi, and how did you find it? | The code of three closed issues passed its tests but failed on the board: the ultrasonic pin did not open, the Base Hat at `0x08` was not detected, and `lgpio` did not install on that OS. We found it by running on the hardware | [Sprint Review 2](sprint-review-2.md) |
| How does the station react to a round of the game? | The API publishes the result on `cmd/feedback` after each guess. The daemon shows a pattern for 3 s (fast blink and three beeps for a Whisperer, steady and one beep for a hit, slow blink for a miss), ignores the conditions meanwhile, and then the LED goes back to them. `STATION_FEEDBACK=0` turns it off | [actuator rules](actuator-rules.md#game-feedback-35) |
| How does the LED not flicker? | Hysteresis: it switches to a worse state after 2 equal readings and back to a better one after 6. The buzzer plays at most once every 10 minutes | [actuator rules](actuator-rules.md) |

### Data pipeline

| Question | Short answer | Where |
|----------|--------------|-------|
| Why MQTT? | The daemon does not need to know who listens: Telegraf, the API and the tests subscribe without changing it. Topics are versioned (`v1`) | [architecture](architecture.md#mqtt-topics) |
| Why Telegraf and not our own service? | Less code to maintain, and it already does MQTT to InfluxDB | ADR-5 |
| Why InfluxDB and Grafana, and not ThingsBoard? | Lighter on the Pi, and made for time series | ADR-2 |
| Why two databases? | InfluxDB for readings over time, SQLite for players, sessions and scores. Each for what it is good at | [architecture](architecture.md#game-database-sqlite) |
| Why Docker for some parts and not for others? | The third-party services install in one command with Docker; our Python needs direct access to GPIO and I2C, so it runs natively | ADR-3 |
| What starts at boot, and how? | Three systemd units (stack, station, API) and a cron job for the daily backup. The installer refuses to start with the placeholder passwords | [`deploy/`](../deploy/README.md) |
| What does the Pi report about itself? | CPU temperature, load, memory and disk, every 60 s, on `.../health` | [architecture](architecture.md#mqtt-topics) |

### Game and API

| Question | Short answer | Where |
|----------|--------------|-------|
| How is a guess scored? | `base = 100 × (1 − error / tolerance)`, never below 0. At 90 or more it is a Nature Whisperer (+20). Three hits in a row give ×1.2, five give ×1.5 | [game design](game-design.md#scoring) |
| Why is the light tolerance relative? | We see brightness roughly on a logarithmic scale: missing by 200 lux is great in the sun and terrible at dusk | [game design](game-design.md#scoring) |
| How do you stop the player from looking the answer up? | The real value is never sent before the guess: the API asks the station for a fresh measurement when the guess arrives | [API contract](api-contract.md) |
| What if the station does not answer? | After 3 s the round is void: no points, and the streak is kept | [backend README](../backend/README.md) |
| How is the walk verdict computed? | Each factor has bands, and the worst one wins. Hot and humid together is poor even if each alone is only fair | [conditions](conditions.md) |
| Why FastAPI? | Typed requests and an OpenAPI document for free | ADR-1 |
| How do you test it without the hardware? | The scoring and the verdict are pure functions, the API runs with a fake readings store, and every sensor has a simulated mode | `backend/tests/`, `station/tests/` |
| Why only a nickname? | No personal data is stored, and no password to lose. The keeper can delete an offensive nickname | [game design](game-design.md#leaderboard) |

### Web UI, quality and process

| Question | Short answer | Where |
|----------|--------------|-------|
| Why no framework, no build step and no CDN? | The Pi must serve everything with no internet, and anyone can edit a file and refresh | ADR-4 |
| How do you know the UI mock is faithful? | A script compares 400 games against the real scoring code and finds 0 differences | `frontend/tests/check_mock_parity.py` |
| What did you do for accessibility? | Large targets, nothing shown by colour alone, keyboard, reflow at 320 px, labels that match what is read. Lighthouse 100 and axe with no findings | [frontend README](../frontend/README.md#accessibility) |
| What does the map do with no internet? | Leaflet is in the repository, and the markers show over a plain background with the same information as a list | [frontend README](../frontend/README.md) |
| What does the CI do? | Lint with ruff, the backend tests and the station tests on every pull request | [`ci.yml`](../.github/workflows/ci.yml) |
| How do you keep secrets out of the repository? | `.env` is ignored, `.env.example` has placeholders, and the whole history was scanned with gitleaks (clean). The development defaults are public and must be changed | [CONTRIBUTING](../CONTRIBUTING.md) |
| What did you cut, and why? | Battery and the outdoor test (no battery), notifications and edge AI (*Could*). It was decided with the backlog priorities on 3 December | [backlog](product-backlog.md#cut-on-3-december) |
| What is still missing? | The LCD was not built, and the official forecast and air quality are shown next to the verdict but do not change it. See the [release notes](release-notes-v1.0.md) | |
| What would you do differently? | Test on the real hardware from sprint 1, and review each other's pull requests | |
| How did you split the work? | By area, with the board and one milestone per sprint; contracts first (MQTT topics, JSON, API) so that four people worked at once | [wiki](https://github.com/Mirenlepee/IoT_Final_Project/wiki/Team-and-contributions) |

## 5. Rehearsal log

The issue is done when **one full rehearsal fits in 15 minutes**. Write every rehearsal.

| Date | Duration | Who watched the timer | What went wrong | What we changed |
|------|----------|-----------------------|-----------------|-----------------|
| | | | | |
| | | | | |
