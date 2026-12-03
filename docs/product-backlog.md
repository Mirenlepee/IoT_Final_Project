# Product backlog

Product backlog and prioritised user stories of **Geo-Adventure "Nature Guess"**. The [issues](https://github.com/Mirenlepee/IoT_Final_Project/issues) are the backlog; this page consolidates them as user stories, fixes the MVP scope and records the team's working agreements. Snapshot of 10 November 2026: the issues and the [project board](https://github.com/users/Mirenlepee/projects/2) are the source of truth for the current status.

## Vision

A portable Raspberry Pi 5 station with Grove sensors (light, temperature, humidity, ultrasonic distance) is placed outdoors. Instead of just displaying the values, it turns them into a **nature guessing game**: the player guesses a quantity, the station reveals the real measurement and scores the guess. The game trains real nature intuition and invites repeated visits to different outdoor spots.

## Personas

| Persona | Who | Needs |
|---------|-----|-------|
| **Player** | A park visitor (alone, with friends or with children) with a smartphone | A fun game of a couple of minutes that works in daylight, outdoors and with little patience; feedback they can feel (LEDs, buzzer) and a reason to come back |
| **Station keeper** | A team member or park volunteer who installs and looks after the station | To check that sensors and services work, to leave the station running unattended on battery, and to understand the data it collects |
| **Instructor** | The course instructor who evaluates the project | A public, documented and reproducible repository, a tagged MVP and a working demonstration |

## User stories

Priorities use MoSCoW (labels `priority: must`, `priority: should`, `priority: could`). Sprints: 1 = Foundation and hardware, 2 = End-to-end functionality, 3 = Final MVP (stabilization and delivery).

| ID | Story | Priority | Sprint | Issues |
|----|-------|----------|--------|--------|
| US-01 | As a **player**, I want to be asked about the conditions around me (light, temperature, humidity, distance) and enter my guess from my phone, then see the real sensor values and my score, so that I learn how close my intuition was. | Must | 2 | [#4](https://github.com/Mirenlepee/IoT_Final_Project/issues/4), [#23](https://github.com/Mirenlepee/IoT_Final_Project/issues/23), [#26](https://github.com/Mirenlepee/IoT_Final_Project/issues/26), [#27](https://github.com/Mirenlepee/IoT_Final_Project/issues/27), [#28](https://github.com/Mirenlepee/IoT_Final_Project/issues/28) |
| US-02 | As a **player**, I want streaks, a "Nature Whisperer" bonus for near-perfect guesses and difficulty levels, so that I am motivated to improve and play again. | Must | 2 | [#4](https://github.com/Mirenlepee/IoT_Final_Project/issues/4), [#23](https://github.com/Mirenlepee/IoT_Final_Project/issues/23) |
| US-03 | As a **player**, I want to know whether the conditions are good, fair or poor for a walk, so that I can decide whether to stay outside. | Must | 2 | [#21](https://github.com/Mirenlepee/IoT_Final_Project/issues/21), [#26](https://github.com/Mirenlepee/IoT_Final_Project/issues/26) |
| US-04 | As a **player**, I want the station itself to react with LEDs, a buzzer and a small display, so that I get instant physical feedback without looking at my phone. | Must | 2–3 | [#10](https://github.com/Mirenlepee/IoT_Final_Project/issues/10), [#11](https://github.com/Mirenlepee/IoT_Final_Project/issues/11), [#22](https://github.com/Mirenlepee/IoT_Final_Project/issues/22), [#35](https://github.com/Mirenlepee/IoT_Final_Project/issues/35) |
| US-05 | As a **player**, I want a leaderboard and my own history of rounds, so that I can compare myself with others and see my progress. | Must | 2–3 | [#24](https://github.com/Mirenlepee/IoT_Final_Project/issues/24), [#27](https://github.com/Mirenlepee/IoT_Final_Project/issues/27), [#33](https://github.com/Mirenlepee/IoT_Final_Project/issues/33) |
| US-06 | As a **player**, I want the web UI to be easy to use outdoors (bright sunlight, one hand, large controls, readable contrast), so that I can play comfortably anywhere. | Should | 3 | [#42](https://github.com/Mirenlepee/IoT_Final_Project/issues/42) |
| US-07 | As a **player**, I want to see a map of the play spots, so that I can discover and choose new places to visit. | Should | 3 | [#34](https://github.com/Mirenlepee/IoT_Final_Project/issues/34) |
| US-08 | As a **player**, I want local readings put in context with data from a trusted external source (e.g. weather or air quality), so that I understand the conditions better. | Should | 2–3 | [#30](https://github.com/Mirenlepee/IoT_Final_Project/issues/30), [#37](https://github.com/Mirenlepee/IoT_Final_Project/issues/37) |
| US-09 | As a **station keeper**, I want sensor readings to be calibrated, validated and available in a simulated mode, so that the values shown to players are trustworthy and the team can develop and demo without the hardware. | Must | 1–2 | [#5](https://github.com/Mirenlepee/IoT_Final_Project/issues/5), [#6](https://github.com/Mirenlepee/IoT_Final_Project/issues/6), [#7](https://github.com/Mirenlepee/IoT_Final_Project/issues/7), [#8](https://github.com/Mirenlepee/IoT_Final_Project/issues/8), [#9](https://github.com/Mirenlepee/IoT_Final_Project/issues/9), [#14](https://github.com/Mirenlepee/IoT_Final_Project/issues/14) |
| US-10 | As a **station keeper**, I want a live dashboard of the station readings, so that I can check that the sensors work and see how the conditions evolve. | Must | 1–2 | [#12](https://github.com/Mirenlepee/IoT_Final_Project/issues/12), [#16](https://github.com/Mirenlepee/IoT_Final_Project/issues/16), [#17](https://github.com/Mirenlepee/IoT_Final_Project/issues/17), [#18](https://github.com/Mirenlepee/IoT_Final_Project/issues/18), [#19](https://github.com/Mirenlepee/IoT_Final_Project/issues/19) |
| US-11 | As a **station keeper**, I want to monitor the Raspberry Pi's health (CPU temperature, load, memory, disk), so that I can detect problems before the station fails. | Should | 2 | [#20](https://github.com/Mirenlepee/IoT_Final_Project/issues/20) |
| US-12 | As a **station keeper**, I want the whole system to start automatically at boot, run on battery and withstand the weather, so that I can leave the station in the park without a laptop. *(Battery power [cut on 3 December](#cut-on-3-december).)* | Must | 2–3 | [#31](https://github.com/Mirenlepee/IoT_Final_Project/issues/31), [#40](https://github.com/Mirenlepee/IoT_Final_Project/issues/40) |
| US-13 | As a **station keeper**, I want simple analytics (averages, medians and trends) of the readings, so that I can understand how conditions change over time at each spot. | Must | 3 | [#36](https://github.com/Mirenlepee/IoT_Final_Project/issues/36) |
| US-14 | As a **station keeper**, I want to be alerted (Telegram or ntfy) when the station detects unusual readings, so that I can react without being on site. | Could | 3 | [#38](https://github.com/Mirenlepee/IoT_Final_Project/issues/38), [#39](https://github.com/Mirenlepee/IoT_Final_Project/issues/39) |
| US-15 | As the **instructor**, I want a public repository with clear documentation, a documented API and a tagged MVP that I can see running in a real outdoor setting, so that I can evaluate and reproduce the project. *(Outdoor setting [cut on 3 December](#cut-on-3-december).)* | Must | 3 | [#41](https://github.com/Mirenlepee/IoT_Final_Project/issues/41), [#43](https://github.com/Mirenlepee/IoT_Final_Project/issues/43), [#44](https://github.com/Mirenlepee/IoT_Final_Project/issues/44), [#45](https://github.com/Mirenlepee/IoT_Final_Project/issues/45), [#46](https://github.com/Mirenlepee/IoT_Final_Project/issues/46), [#47](https://github.com/Mirenlepee/IoT_Final_Project/issues/47), [#48](https://github.com/Mirenlepee/IoT_Final_Project/issues/48), [#49](https://github.com/Mirenlepee/IoT_Final_Project/issues/49), [#50](https://github.com/Mirenlepee/IoT_Final_Project/issues/50) |

Issues that are not user stories but make the work possible (enablers and process): [#1](https://github.com/Mirenlepee/IoT_Final_Project/issues/1) (repository, conventions), [#2](https://github.com/Mirenlepee/IoT_Final_Project/issues/2) (project board), [#3](https://github.com/Mirenlepee/IoT_Final_Project/issues/3) (this backlog), [#13](https://github.com/Mirenlepee/IoT_Final_Project/issues/13) (architecture decisions), [#15](https://github.com/Mirenlepee/IoT_Final_Project/issues/15) (Sprint Review 1), [#25](https://github.com/Mirenlepee/IoT_Final_Project/issues/25) (REST API skeleton), [#29](https://github.com/Mirenlepee/IoT_Final_Project/issues/29) (continuous integration), [#32](https://github.com/Mirenlepee/IoT_Final_Project/issues/32) (Sprint Review 2).

## MoSCoW and the MVP cut line

**The MVP is everything labelled `priority: must`.** It is what is delivered through ALUD on 11 December and tagged as release `v1.0`.

| Priority | Issues | Rule |
|----------|--------|------|
| **Must** | 39 | Required for the MVP. Not negotiable: if a Must slips, we cut scope elsewhere. |
| **Should** | 9 | Important; included if time allows. Started only when the Musts of the sprint are on track. |
| **Could** | 2 | Nice to have ([#38](https://github.com/Mirenlepee/IoT_Final_Project/issues/38) notifications, [#39](https://github.com/Mirenlepee/IoT_Final_Project/issues/39) edge AI). First to be dropped if anything slips. |
| **Won't (for now)** | — | Out of scope for this delivery: multiple stations, user accounts with passwords or social login, a native mobile app, voice commands, cloud deployment. |

The **Must stories** (US-01, US-02, US-03, US-04, US-05, US-09, US-10, US-12, US-13, US-15) form the MVP. Within them, a few issues are labelled Should and are done only if time allows: [#11](https://github.com/Mirenlepee/IoT_Final_Project/issues/11) (Test the LCD display and buttons for on-station interaction), [#31](https://github.com/Mirenlepee/IoT_Final_Project/issues/31) (Portable power and weather-protective enclosure), [#45](https://github.com/Mirenlepee/IoT_Final_Project/issues/45) (Code quality pass: structure, comments and formatting). The remaining stories are US-06 (Should), US-07 (Should), US-08 (Should), US-11 (Should), US-14 (Could).

### Cut on 3 December

- **Battery power and the outdoor field test** ([#41](https://github.com/Mirenlepee/IoT_Final_Project/issues/41), Must): the team has no battery, so the station cannot run outdoors without a cable. US-12 keeps the start at boot ([#40](https://github.com/Mirenlepee/IoT_Final_Project/issues/40)), and US-15 no longer includes a real outdoor setting. The battery part of [#31](https://github.com/Mirenlepee/IoT_Final_Project/issues/31) was not done either.
- **Notifications and edge AI** ([#38](https://github.com/Mirenlepee/IoT_Final_Project/issues/38), [#39](https://github.com/Mirenlepee/IoT_Final_Project/issues/39), US-14): the two *Could* items.

## Sprint plan

| Sprint | Dates | Goal / checkpoint | Must | Should | Could |
|--------|-------|-------------------|------|--------|-------|
| Sprint 1 | 3 Nov → 17 Nov | Foundation and hardware. Sprint Review 1 (17 Nov): everything under control towards the MVP. Repository and board set up, prioritised backlog, architecture defined, sensors and actuators tested on the Raspberry Pi, plan for the next sprints. | 14 | 1 | 0 |
| Sprint 2 | 17 Nov → 3 Dec | End-to-end functionality. Sprint Review 2 (3 Dec): partial functionality working, at least one complete flow from sensor to storage and visualisation, shown live. | 13 | 4 | 0 |
| Sprint 3 | 3 Dec → 11 Dec | Final MVP: stabilization and delivery. MVP delivered through ALUD (11 Dec) and tagged as a release (v1.0). Demonstration in the week of 14 Dec. | 12 | 4 | 2 |

### Sprint 1

| Issue | Title | Priority | Size | Story |
|-------|-------|----------|------|-------|
| [#1](https://github.com/Mirenlepee/IoT_Final_Project/issues/1) | Set up repository structure, conventions and collaborators | Must | S | Enabler |
| [#2](https://github.com/Mirenlepee/IoT_Final_Project/issues/2) | Configure the GitHub Projects board | Must | S | Enabler |
| [#3](https://github.com/Mirenlepee/IoT_Final_Project/issues/3) | Write the product backlog and prioritised user stories (wiki) | Must | M | Enabler |
| [#4](https://github.com/Mirenlepee/IoT_Final_Project/issues/4) | Design the Nature Guess game: questions, scoring and leaderboard rules | Must | M | US-01, US-02 |
| [#5](https://github.com/Mirenlepee/IoT_Final_Project/issues/5) | Prepare the Raspberry Pi 5: OS, network, Python and Grove/GPIO libraries | Must | M | US-09 |
| [#6](https://github.com/Mirenlepee/IoT_Final_Project/issues/6) | Hardware inventory and wiring plan | Must | S | US-09 |
| [#7](https://github.com/Mirenlepee/IoT_Final_Project/issues/7) | Read the light sensor (analogue) and calibrate it to lux | Must | M | US-09 |
| [#8](https://github.com/Mirenlepee/IoT_Final_Project/issues/8) | Read the temperature and humidity sensor | Must | M | US-09 |
| [#9](https://github.com/Mirenlepee/IoT_Final_Project/issues/9) | Read the ultrasonic distance sensor | Must | M | US-09 |
| [#10](https://github.com/Mirenlepee/IoT_Final_Project/issues/10) | Test LED(s) and buzzer as actuators | Must | S | US-04 |
| [#11](https://github.com/Mirenlepee/IoT_Final_Project/issues/11) | Test the LCD display and buttons for on-station interaction | Should | M | US-04 |
| [#12](https://github.com/Mirenlepee/IoT_Final_Project/issues/12) | Spike: InfluxDB + Grafana running with sample data | Must | M | US-10 |
| [#13](https://github.com/Mirenlepee/IoT_Final_Project/issues/13) | Define the system architecture and key technology decisions | Must | M | Enabler |
| [#14](https://github.com/Mirenlepee/IoT_Final_Project/issues/14) | Sensor abstraction module with a simulated mode | Must | M | US-09 |
| [#15](https://github.com/Mirenlepee/IoT_Final_Project/issues/15) | Prepare Sprint Review 1 (17 Nov) and plan Sprint 2 | Must | S | Enabler |

### Sprint 2

| Issue | Title | Priority | Size | Story |
|-------|-------|----------|------|-------|
| [#16](https://github.com/Mirenlepee/IoT_Final_Project/issues/16) | Install and configure a local Mosquitto MQTT broker on the Pi | Must | S | US-10 |
| [#17](https://github.com/Mirenlepee/IoT_Final_Project/issues/17) | Sensor daemon: sample periodically and publish to MQTT | Must | M | US-10 |
| [#18](https://github.com/Mirenlepee/IoT_Final_Project/issues/18) | Ingest MQTT readings into InfluxDB | Must | M | US-10 |
| [#19](https://github.com/Mirenlepee/IoT_Final_Project/issues/19) | Grafana dashboard v1: live station readings | Must | M | US-10 |
| [#20](https://github.com/Mirenlepee/IoT_Final_Project/issues/20) | Monitor Raspberry Pi health (CPU temperature, load, memory, disk) | Should | S | US-11 |
| [#21](https://github.com/Mirenlepee/IoT_Final_Project/issues/21) | Qualitative conditions levels: good / fair / poor for a walk | Must | M | US-03 |
| [#22](https://github.com/Mirenlepee/IoT_Final_Project/issues/22) | Actuator rules: conditions trigger LED and buzzer | Must | M | US-04 |
| [#23](https://github.com/Mirenlepee/IoT_Final_Project/issues/23) | Game logic module: scoring, Nature Whisperer bonus, streaks, difficulty | Must | M | US-01, US-02 |
| [#24](https://github.com/Mirenlepee/IoT_Final_Project/issues/24) | SQLite schema and data-access layer: players, spots, rounds and scores | Must | M | US-05 |
| [#25](https://github.com/Mirenlepee/IoT_Final_Project/issues/25) | REST API skeleton with health endpoint and OpenAPI generation | Must | S | Enabler |
| [#26](https://github.com/Mirenlepee/IoT_Final_Project/issues/26) | API: sensor readings endpoints (latest, history, conditions) | Must | M | US-01, US-03 |
| [#27](https://github.com/Mirenlepee/IoT_Final_Project/issues/27) | API: game endpoints (players, rounds, guesses, leaderboard) | Must | L | US-01, US-05 |
| [#28](https://github.com/Mirenlepee/IoT_Final_Project/issues/28) | Web UI (mobile-first): play a round from your phone | Must | L | US-01 |
| [#29](https://github.com/Mirenlepee/IoT_Final_Project/issues/29) | GitHub Actions: lint and tests on every pull request | Should | S | Enabler |
| [#30](https://github.com/Mirenlepee/IoT_Final_Project/issues/30) | Spike: choose and test a third-party data API | Should | S | US-08 |
| [#31](https://github.com/Mirenlepee/IoT_Final_Project/issues/31) | Portable power and weather-protective enclosure | Should | M | US-12 |
| [#32](https://github.com/Mirenlepee/IoT_Final_Project/issues/32) | Prepare Sprint Review 2 (3 Dec) and plan Sprint 3 | Must | S | Enabler |

### Sprint 3

| Issue | Title | Priority | Size | Story |
|-------|-------|----------|------|-------|
| [#33](https://github.com/Mirenlepee/IoT_Final_Project/issues/33) | Web UI: leaderboard and player history | Must | M | US-05 |
| [#34](https://github.com/Mirenlepee/IoT_Final_Project/issues/34) | Map of play spots with Leaflet and OpenStreetMap | Should | M | US-07 |
| [#35](https://github.com/Mirenlepee/IoT_Final_Project/issues/35) | Connect the game to the station actuators (LED, buzzer, LCD) | Must | M | US-04 |
| [#36](https://github.com/Mirenlepee/IoT_Final_Project/issues/36) | Simple analytics: averages, medians and trends | Must | M | US-13 |
| [#37](https://github.com/Mirenlepee/IoT_Final_Project/issues/37) | Integrate the third-party data source into the product | Should | M | US-08 |
| [#38](https://github.com/Mirenlepee/IoT_Final_Project/issues/38) | Notifications via Telegram bot or ntfy | Could | M | US-14 |
| [#39](https://github.com/Mirenlepee/IoT_Final_Project/issues/39) | Edge AI: anomaly detection on sensor data | Could | L | US-14 |
| [#40](https://github.com/Mirenlepee/IoT_Final_Project/issues/40) | Run everything at boot: systemd services and cron jobs | Must | M | US-12 |
| [#41](https://github.com/Mirenlepee/IoT_Final_Project/issues/41) | Outdoor field test in a real park | Must | L | US-15 |
| [#42](https://github.com/Mirenlepee/IoT_Final_Project/issues/42) | Accessibility and outdoor usability pass on the web UI | Should | M | US-06 |
| [#43](https://github.com/Mirenlepee/IoT_Final_Project/issues/43) | Document the REST API with OpenAPI | Must | S | US-15 |
| [#44](https://github.com/Mirenlepee/IoT_Final_Project/issues/44) | README and wiki: functional description, sensors/actuators, connections, code structure | Must | L | US-15 |
| [#45](https://github.com/Mirenlepee/IoT_Final_Project/issues/45) | Code quality pass: structure, comments and formatting | Should | M | US-15 |
| [#46](https://github.com/Mirenlepee/IoT_Final_Project/issues/46) | Public-repo readiness: secrets audit and visibility | Must | S | US-15 |
| [#47](https://github.com/Mirenlepee/IoT_Final_Project/issues/47) | End-to-end QA and bug bash | Must | M | US-15 |
| [#48](https://github.com/Mirenlepee/IoT_Final_Project/issues/48) | Tag and publish release v1.0 | Must | S | US-15 |
| [#49](https://github.com/Mirenlepee/IoT_Final_Project/issues/49) | Prepare the ALUD submission (11 Dec): zip, links and joint reflection | Must | S | US-15 |
| [#50](https://github.com/Mirenlepee/IoT_Final_Project/issues/50) | Prepare the in-person demonstration (week of 14 Dec) | Must | M | US-15 |

## Working agreements

### Size legend

Every issue states its size in its description:

| Size | Effort |
|------|--------|
| **S** | Less than half a day |
| **M** | About one day |
| **L** | Two days or more |

### Definition of Done

An item is **Done** when all of these are true:

- [ ] The acceptance criteria of the issue are met.
- [ ] It works on the Raspberry Pi, or in simulated mode when no hardware is involved, and it has been tested.
- [ ] The code is readable, formatted and commented (docstrings and comments that explain the *why*).
- [ ] The pull request has been reviewed and approved by a teammate and merged into `main`.
- [ ] The issue is closed through `Closes #N` and its card is in **Done** on the board.
- [ ] Documentation is updated when behaviour, wiring or configuration changes (README, wiki, OpenAPI).
- [ ] No secrets are committed and new configuration variables are listed in `.env.example`.

### Backlog hygiene

Every issue has a milestone (sprint), a `priority:` label and a size. On 10 November 2026 all 50 issues meet this rule. New issues must be completed the same way when they are created.
