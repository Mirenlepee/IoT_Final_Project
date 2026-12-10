# Geo-Adventure "Nature Guess"

> Final project of *Desarrollo de Aplicaciones para Internet de las Cosas*
> (Deusto, 2026-27) — theme: **IoT for Reconnecting with Nature**.

[![CI](https://github.com/Mirenlepee/IoT_Final_Project/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mirenlepee/IoT_Final_Project/actions/workflows/ci.yml)

Nature Guess is a portable **Raspberry Pi 5 station** that turns environmental
measurements into a guessing game. Instead of just showing the temperature, the
light or the distance to a tree, it asks the player to **guess them first** —
*How bright is it here? What is the temperature? How far away is that tree?* —
then reveals the real readings and scores the guess. The goal is to train real
nature intuition and to invite repeated visits to different green spots of
Bilbao.

The station measures with Grove sensors, publishes everything over MQTT, stores
the readings in InfluxDB (with a Grafana dashboard), and serves a mobile web
game from the Pi itself: players only need a phone and a browser.

| Start | Question | Reveal | Results | Leaderboard | Map |
|:-----:|:--------:|:------:|:-------:|:-----------:|:---:|
| <img src="docs/images/ui-start.png" width="150" alt="Start screen: nickname and level"> | <img src="docs/images/ui-question.png" width="150" alt="Question screen with a numeric input"> | <img src="docs/images/ui-reveal.png" width="150" alt="Reveal screen: your guess against the station's measurement"> | <img src="docs/images/ui-results.png" width="150" alt="Results of a game, round by round"> | <img src="docs/images/ui-leaderboard.png" width="150" alt="Leaderboard"> | <img src="docs/images/ui-map.png" width="150" alt="Map of play spots with the walk conditions of each"> |

*The screenshots use the UI's built-in mock data (the yellow strip says so).*

## Contents

[What it does](#what-it-does) · [How it works](#how-it-works) ·
[Hardware](#hardware-sensors-and-actuators) · [Quickstart](#quickstart) ·
[Configuration](#configuration) · [Demo on the Pi](#demo-on-the-raspberry-pi) ·
[Code structure](#code-structure) · [API](#rest-api) ·
[Third-party tools](#third-party-tools-and-data) · [Checks](#checks) ·
[Team](#team-and-project-management)

## What it does

**For the player** (on a phone, no app to install):

- Play a **session** of 3 to 5 questions (light, temperature, humidity, distance)
  at one of three difficulty levels. The real value is measured **when the guess
  is sent**, so it cannot be looked up beforehand.
- Score up to 100 points per guess, with **streak multipliers** and a **Nature
  Whisperer** bonus for near-perfect guesses ([rules](docs/game-design.md)).
- A **leaderboard** (all parks or this one, all time or today) and **My games**
  with the player's records. No accounts: a nickname is enough.
- A **walk verdict** — good, fair or poor for a walk — from the station's readings
  ([thresholds](docs/conditions.md)).
- A **map of the play spots** (Leaflet + OpenStreetMap) with the conditions and
  best score of each. It still works, as a list, without internet.
- Made for sunlight and one hand: light theme only, 60 px touch targets, numeric
  keypad, nothing shown by colour alone (Lighthouse accessibility 100,
  [details](frontend/README.md#accessibility)).

**For the station keeper:**

- A **Grafana dashboard** with the live readings and the Raspberry Pi's own
  health (CPU temperature, load, memory, disk).
- **LED and buzzer** react to the walk conditions ([rules](docs/actuator-rules.md)), and for
  3 seconds to every round of the game: fast blink and three beeps for a Nature Whisperer,
  steady light and one beep for a hit, slow blink for a miss.
- A **daily report** per spot with averages, medians and trends
  (`GET /api/reports/daily`).
- Everything **starts at boot** with systemd, and the database is backed up daily
  with cron ([`deploy/`](deploy/)). The boot sequence itself still has to be
  verified on the Pi.
- A **simulated mode** for every sensor, so the whole system runs on a laptop.

- **Official data next to the station's** (#37): the map shows, for the station's spot,
  the Open-Meteo forecast against what the sensors say, the UV index and the air-quality
  index of the nearest official station (`GET /api/external`). It needs internet on the
  Pi, and without it the block is simply not shown: the game never depends on it.

**Not in v1.0** (cut, see the [backlog](docs/product-backlog.md#cut-on-3-december)):
battery power and the outdoor field test, Telegram/ntfy notifications, edge-AI
anomaly detection and the LCD display.

## How it works

```mermaid
flowchart TB
    PHONE["Player's phone<br/>web UI, port 8000"]
    KEEPER["Station keeper<br/>Grafana, port 3000"]
    subgraph PI["Raspberry Pi 5"]
        API["REST API + game logic<br/>FastAPI, serves the web UI"]
        SQLITE[("SQLite<br/>players, spots, scores")]
        BROKER{{"Mosquitto<br/>MQTT broker"}}
        DAEMON["Station daemon<br/>Python"]
        HW["Grove sensors,<br/>LED and buzzer"]
        TELEGRAF["Telegraf"]
        INFLUX[("InfluxDB")]
        GRAFANA["Grafana"]
    end
    PHONE --> API
    API <--> SQLITE
    API <-->|"measure"| BROKER
    API -->|"readings"| INFLUX
    BROKER <-->|"telemetry every 10 s,<br/>measure, feedback"| DAEMON
    DAEMON <--> HW
    BROKER --> TELEGRAF --> INFLUX --> GRAFANA
    KEEPER --> GRAFANA
```

1. **The daemon is the only process that touches the hardware.** Every 10 s it
   reads each sensor five times, validates the median and publishes a JSON
   reading to MQTT ([format](docs/architecture.md#sensor-reading-json)).
2. **Telegraf** copies each reading into **InfluxDB**; **Grafana** draws it.
3. When a player sends a guess, the **API asks the daemon for a fresh
   measurement** over MQTT, scores the guess with the pure
   [`backend/game`](backend/game/) module and stores the round in **SQLite**.
4. The **web UI** is plain HTML, CSS and JavaScript (no build step, no CDN)
   served by the API itself, so the Pi needs no internet to be played.

Full design, flows, MQTT topics and the decision records:
[`docs/architecture.md`](docs/architecture.md).

## Hardware: sensors and actuators

A Raspberry Pi 5 with a **Grove Base Hat** (3.3 V). Full inventory, pin and I2C
maps, electrical rules and the assembly checklist:
[`docs/hardware.md`](docs/hardware.md) — the single source of truth.

| Module | Kind | Port | GPIO (BCM) | What it gives the game |
|--------|------|------|------------|------------------------|
| Grove Light Sensor v1.2 | sensor, analogue | `A0` | ADC channel 0 | Light (lux), calibrated with [`calibrate_light.py`](station/README.md#light-calibration) |
| Grove Temperature & Humidity v1.2 | sensor, digital | `D22` | 22 | Temperature (°C) and humidity (% RH) |
| Grove Ultrasonic Ranger | sensor, digital | `D16` | 16 | Distance (cm) |
| Grove Red LED Button | actuator | `D5` | 5 (LED), 6 (button) | LED shows the walk conditions and how each round went |
| Grove Buzzer | actuator | `D18` | 18 | Sound for poor conditions and for hits and Nature Whisperer rounds |

Power the Pi off before plugging or unplugging a module. The Pi 5 does not
support `RPi.GPIO`, so the station uses `gpiozero` with the `lgpio` backend and
`smbus2` ([why](docs/raspberry-pi-setup.md#7-why-the-pi-5-needs-different-libraries)).

## Quickstart

### A. Look at the web UI (no setup)

The UI ships with an in-browser mock of the API, so it can be tried with only
Python. From the repository root:

```bash
python -m http.server 8080 --directory frontend
```

Open <http://localhost:8080/?mock>. [More options](frontend/README.md#try-it-without-the-api).

### B. The whole system on a laptop, with simulated sensors

Needs Python 3.11+, Docker (Desktop on Windows/macOS, or Engine with Compose)
and Git.

```bash
git clone https://github.com/Mirenlepee/IoT_Final_Project.git
cd IoT_Final_Project
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt                 # the API, and paho-mqtt for the daemon
cp .env.example .env                                    # then replace the change-me values

# 1. Mosquitto, Telegraf, InfluxDB and Grafana
docker compose --env-file .env -f deploy/docker-compose.yml up -d

# 2. The station daemon with simulated sensors (own terminal)
python -m station.daemon.mqtt_daemon --mode simulated

# 3. The API and the web UI (another terminal, from backend/)
cd backend
export GAME_DB_PATH=data/game.db                        # Windows: set GAME_DB_PATH=data\game.db
python -m storage.init_db                               # creates the database and the 5 spots
uvicorn app.main:app --no-access-log
```

| What | Address |
|------|---------|
| Game | <http://127.0.0.1:8000/> |
| API documentation (Swagger) | <http://127.0.0.1:8000/docs> |
| Grafana | <http://localhost:3000> — *Nature Guess - Live Station Readings* |
| InfluxDB | <http://localhost:8086> |

Without the daemon the game still runs, but every round says "No reading this
time". Details of each part: [backend](backend/README.md),
[station](station/README.md), [frontend](frontend/README.md),
[deploy](deploy/README.md).

### C. On the Raspberry Pi

Flash, wire, install and start the real station: follow
[`docs/raspberry-pi-setup.md`](docs/raspberry-pi-setup.md) once, then
[Demo on the Raspberry Pi](#demo-on-the-raspberry-pi) below.

## Configuration

Settings are read from a local `.env` file that is **never committed**. Copy
[`.env.example`](.env.example) to `.env`; every variable is documented there.
The main ones:

| Variable | Default | What it does |
|----------|---------|--------------|
| `INFLUXDB_USERNAME`, `INFLUXDB_PASSWORD`, `INFLUXDB_TOKEN` | `change-me…` | InfluxDB admin and API token. Shared by Compose, the API and the scripts |
| `GRAFANA_USERNAME`, `GRAFANA_PASSWORD` | `change-me` | Grafana login |
| `STATION_SENSOR_MODE` | `auto` | `auto` (hardware on the Pi, simulated elsewhere), `hardware` or `simulated` |
| `STATION_ID`, `STATION_SPOT_ID` | `station-01`, `dona-casilda` | Who measures and where (a spot of the database) |
| `STATION_SAMPLE_INTERVAL_S`, `STATION_SAMPLE_COUNT` | `10`, `5` | Seconds between readings, and samples per reading (median) |
| `STATION_LIGHT_ADC_CHANNEL`, `STATION_DHT_GPIO`, `STATION_ULTRASONIC_GPIO` | `0`, `22`, `16` | Where the sensors are plugged ([hardware](docs/hardware.md)) |
| `STATION_RULES` | `1` | `0` turns the LED and buzzer rules off |
| `STATION_FEEDBACK`, `STATION_FEEDBACK_SECONDS` | `1`, `3` | `0` stops the LED and buzzer reacting to each round of the game, and how long the pattern lasts |
| `MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`, `MQTT_PASSWORD` | `127.0.0.1`, `1883` | The local broker |
| `GAME_DB_PATH` | `/var/lib/nature-guess/game.db` | SQLite file of players, spots and scores |
| `SPOT_ID` | `dona-casilda` | Spot where the station is installed now |
| `API_HOST`, `API_PORT`, `LOG_LEVEL` | `127.0.0.1`, `8000`, `INFO` | API (`0.0.0.0` on the Pi, so phones can reach it) |
| `INFLUXDB_URL` | `http://localhost:8086` | Where the API reads the readings |

> The development defaults (`admin`, `adminadmin`, `nature-guess-dev-token`) are
> public. Replace them in `.env` on any machine other people can reach.
> [`deploy/install.sh`](deploy/install.sh) refuses to start the Pi's services
> while the `change-me` placeholders are still there.

## Demo on the Raspberry Pi

Everything runs on the Pi (station, MQTT, InfluxDB, Grafana, API and web UI). A
laptop and a phone on the same network only need a browser. Go through these
steps **on the station before the day of the demo**.

### 1. Prepare the Pi (once, with internet)

Start from a Pi set up as in the
[setup guide](docs/raspberry-pi-setup.md) (user `station`, host `pi`).

```bash
ssh station@pi.local
git clone https://github.com/Mirenlepee/IoT_Final_Project.git
cd IoT_Final_Project                          # if it was already there: git switch main && git pull
./station/scripts/provision_pi.sh

curl -fsSL https://get.docker.com | sudo sh   # Docker, with Compose
sudo usermod -aG docker $USER
sudo reboot                                   # so that the new groups apply
```

Connect again and finish:

```bash
ssh station@pi.local
cd IoT_Final_Project
/opt/nature-guess/venv/bin/pip install -r backend/requirements.txt
docker compose -f deploy/docker-compose.yml pull
```

Without internet or GitHub access on the Pi, send the code from a laptop that
has an up-to-date clone (only the committed files travel, never `.env` or keys),
then continue with `provision_pi.sh`:

```bash
git archive main | ssh station@pi.local 'mkdir -p IoT_Final_Project && tar -x -C IoT_Final_Project'
```

### 2. Wire and check the sensors

Power the Pi off before plugging anything ([wiring](docs/hardware.md)). Run the
check with the station stopped, or the pins are busy:

```bash
/opt/nature-guess/venv/bin/python station/scripts/check_env.py --strict
```

The light, temperature and humidity, and ultrasonic lines must say `[ ok ]`.
Without a [light calibration](station/README.md#light-calibration) the lux
values are only approximate.

### 3. Start (15 minutes before, so that Grafana has a curve to show)

**By hand**, in three SSH terminals. Docker Compose does not read the
repository's `.env` by itself, but the API does: if the Pi has one, add
`--env-file .env` to every `docker compose` command, run from the repository
root, or the two will disagree on the InfluxDB token.

```bash
# Terminal 1: Mosquitto, Telegraf, InfluxDB, Grafana
cd ~/IoT_Final_Project
docker compose -f deploy/docker-compose.yml up -d

# Terminal 2: the station
cd ~/IoT_Final_Project
STATION_SAMPLE_INTERVAL_S=5 /opt/nature-guess/venv/bin/python -m station.daemon.mqtt_daemon --mode hardware

# Terminal 3: API and web UI
cd ~/IoT_Final_Project/backend
export GAME_DB_PATH=data/demo.db              # delete the file to empty the leaderboard
/opt/nature-guess/venv/bin/python -m storage.init_db
/opt/nature-guess/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
```

**Or at boot**, as systemd services (stack, station and API) plus a daily
backup: copy `.env.example` to `/etc/nature-guess/nature-guess.env`, replace the
`change-me` values and run `sudo deploy/install.sh`
([details](deploy/README.md#automatic-boot-on-raspberry-pi)).

Check, in a fourth terminal:

```bash
curl -s http://127.0.0.1:8000/health          # "status":"ok"
docker exec nature-guess-mosquitto mosquitto_sub -t 'nature-guess/v1/+/telemetry' -v
```

Each message must say `"simulated": false` and have `ok` for the four values.

### 4. Open it from the laptop and the phone

| What | Address |
|------|---------|
| Game | `http://pi.local:8000/` |
| Grafana | `http://pi.local:3000/d/nature-guess?from=now-15m&to=now&refresh=10s` |
| API documentation | `http://pi.local:8000/docs` |

Grafana asks for a login: `GRAFANA_USERNAME` and `GRAFANA_PASSWORD` of the `.env`
the stack was started with, or `admin` / `admin` if it was started without one.

If `pi.local` does not resolve (common on phones), run `hostname -I` on the Pi
and use that address.

Play the demo with **one phone**. The station waits at most 3 s for each
measurement, and the real temperature sensor can retry for longer than that, so a
slow answer counts as "no reading". Run `python backend/scripts/smoke_test.py
--expect-real` first: it plays a whole game and shows the slowest round.

**Network:** do not count on the university Wi-Fi, which may not let devices see
each other. Use a phone's hotspot: it also gives the Pi internet to set its
clock. Teach it to the Pi beforehand:

```bash
sudo nmcli connection add type wifi ifname wlan0 con-name demo ssid '<hotspot-name>' \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk '<hotspot-password>'
```

### 5. Show the actuators

Cover the light sensor with a hand: after two readings (10 s with the demo's 5 s
interval, 20 s at the normal 10 s) the LED turns on and the buzzer beeps twice ([rules](docs/actuator-rules.md)). The same beep sounds at
most once every 10 minutes, so **restart the station after rehearsing**.

Then play a round on the phone: for 3 seconds after each guess the station shows the result
(fast blink and three beeps for a Nature Whisperer, steady light and one beep for a hit, slow
blink for a miss) and goes back to the conditions. Without the game, the same patterns can be
sent by hand with `mosquitto_pub` ([station README](station/README.md#game-feedback)).

### 6. Stop

`Ctrl+C` in terminals 2 and 3, then
`docker compose -f deploy/docker-compose.yml stop` and `sudo shutdown -h now`.

### If something fails

| Symptom | What to do |
|---------|------------|
| A value is `null` or not `ok` in the messages | Check that sensor's cable and port, then run `check_env.py` |
| "No reading this time" in the game | The station is not running, or that sensor is not `ok` |
| The station stops at start-up | Read the error and run `check_env.py`. Last resort: `--mode simulated`, and say so |
| Port 1883 already in use | `sudo systemctl disable --now mosquitto` (a Mosquitto outside Docker) |
| `permission denied` from Docker | Log out and in after `usermod` |
| Grafana is empty | Check the Pi's clock with `date`, or widen the time range |
| A container keeps restarting | `docker compose -f deploy/docker-compose.yml logs <name>` |
| The map has no background | The phone has no internet (normal on the Pi's own hotspot); the markers and the list still work |

More in the [Raspberry Pi setup guide](docs/raspberry-pi-setup.md#8-troubleshooting).

## Code structure

| Folder | Contents |
|--------|----------|
| [`station/`](station/) | Raspberry Pi code. `sensors/` (drivers and simulated mode behind one interface), `daemon/` (MQTT telemetry, health and on-demand measurement), `rules/` (walk conditions and game feedback → LED and buzzer), `scripts/` (provisioning, environment check, light calibration, demos) |
| [`backend/`](backend/) | `app/` (FastAPI: routers for readings, game, spots and reports; MQTT link; InfluxDB store), `game/` (scoring, streaks, difficulty; pure Python), `conditions/` (the good/fair/poor verdict; pure Python), `storage/` (SQLite schema, migrations and the only place with SQL), `scripts/` |
| [`frontend/`](frontend/) | Mobile-first web UI: one module per screen under `js/views/`, `js/api.js` (the only place that knows HTTP), an in-browser mock of the API, vendored Leaflet |
| [`deploy/`](deploy/) | Docker Compose (Mosquitto, Telegraf, InfluxDB, Grafana), Grafana dashboard, systemd units, cron job, installer |
| [`docs/`](docs/) | Architecture, hardware, game design, conditions, API contract, setup guides, backlog |

The rule that shapes the code: **hardware code stays behind small functions**
(`station/sensors/`) so a simulated mode can replace it, and **rules live in
pure modules** (`game/`, `conditions/`) with no I/O, so the tests need no
hardware, network or database.

## REST API

The API documents itself: with it running, open `/docs` (Swagger UI) or
`/redoc`, and `/openapi.json` has the machine-readable description. A copy of
that OpenAPI document is committed as [`docs/openapi.json`](docs/openapi.json)
(a test fails if it is out of date). The hand written contract between the API
and the UI is [`docs/api-contract.md`](docs/api-contract.md).

| Endpoint | Returns |
|----------|---------|
| `GET /health` | Status of the API, SQLite, InfluxDB, MQTT and the station |
| `GET /api/readings/latest`, `GET /api/readings` | Latest value of each sensor, and the history |
| `GET /api/conditions` | Walk verdict (good / fair / poor) with the reasons |
| `POST /api/sessions`, `GET /api/sessions/{id}` | Start a game, or resume it after a reload |
| `POST /api/sessions/{id}/guesses` | Send a guess; the station measures now, and the answer has the score |
| `GET /api/leaderboard` | Top 10 and the player's own place |
| `GET /api/players/{nickname}/history` | A player's games and records |
| `GET /api/spots` | Play spots with their conditions and best score (the map) |
| `GET /api/reports/daily` | Per-spot daily statistics |
| `GET /api/external` | Official forecast and air quality of a spot, and the comparison with the station (`null` blocks without internet) |

## Third-party tools and data

| Tool | Used for | Licence |
|------|----------|---------|
| [Eclipse Mosquitto](https://mosquitto.org/) 2 | MQTT broker | EPL/EDL |
| [Telegraf](https://www.influxdata.com/time-series-platform/telegraf/) 1.32, [InfluxDB](https://www.influxdata.com/) 2.7 | MQTT → time-series storage | MIT |
| [Grafana](https://grafana.com/) 11.2 | Dashboards | AGPL-3.0 |
| [Docker Compose](https://docs.docker.com/compose/) | Runs the four services above | Apache-2.0 |
| [FastAPI](https://fastapi.tiangolo.com/), [Uvicorn](https://www.uvicorn.org/), [Pydantic](https://docs.pydantic.dev/) | REST API and its OpenAPI document | MIT / BSD-3 |
| SQLite | Players, spots and scores | Public domain |
| [paho-mqtt](https://eclipse.dev/paho/), [influxdb-client](https://github.com/influxdata/influxdb-client-python) | MQTT and InfluxDB from Python | EPL/EDL, MIT |
| [gpiozero](https://gpiozero.readthedocs.io/), [lgpio](https://abyz.me.uk/lg/), [smbus2](https://github.com/kplindegaard/smbus2), [Adafruit Blinka and DHT](https://github.com/adafruit/Adafruit_Blinka) | Sensors and actuators on the Pi 5 | MIT / BSD / Unlicense |
| [Leaflet](https://leafletjs.com/) 1.9.4 (vendored in [`frontend/vendor/leaflet/`](frontend/vendor/leaflet/)) | The map | BSD-2-Clause |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Map background, and the list of parks the spots come from | ODbL — © OpenStreetMap contributors |
| [Open-Meteo](https://open-meteo.com/) | Forecast (temperature, humidity, UV index) next to the station's readings. No key | CC BY 4.0 — Weather data by Open-Meteo.com |
| [Open Data Euskadi](https://opendata.euskadi.eus/api-air-quality/) | Official air-quality index of the nearest station. No key | Open Data Euskadi terms, reuse with attribution |
| [httpx](https://www.python-httpx.org/) | The API's calls to those two services | BSD-3 |
| [ruff](https://docs.astral.sh/ruff/), [pytest](https://pytest.org/), GitHub Actions | Lint, tests and CI | MIT |

External data sources the project chose and documented, with how to call them,
are in [`docs/external-data.md`](docs/external-data.md): Open Data Euskadi (air
quality), Open-Meteo (forecast) and OpenStreetMap, all used by the product. The
API calls the first two (cached, with a short timeout) and the phone never does;
`EXTERNAL_DATA=0` in `.env` turns them off. Euskalmet, which needs a key, was not
integrated.

## Checks

Every pull request, and every push to `main`, runs three checks on GitHub
Actions ([`ci.yml`](.github/workflows/ci.yml)): lint with
[ruff](https://docs.astral.sh/ruff/) (settings in [`ruff.toml`](ruff.toml)), the
backend tests and the station tests. None of them needs hardware.

To run the same checks on your computer before you push (Python 3.11 or newer),
from the repository root:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-ci.txt

ruff check .                     # Lint (ruff)
python -m pytest backend         # Backend tests
python -m pytest station/tests   # Station tests
```

With the system running (quickstart B, or on the Pi),
`python backend/scripts/smoke_test.py` plays a whole game over HTTP and checks every
link of the chain in about 5 seconds. The full test plan and its results are in
[`docs/qa.md`](docs/qa.md).

The CI installs exactly [`requirements-ci.txt`](requirements-ci.txt), so a
check that passes here passes there. A red check on your pull request means
that one of these commands fails: run it, fix it and push again.

## Team and project management

| Name                   | GitHub                                         | Main areas |
|------------------------|------------------------------------------------|------------|
| Miren Lepee            | [Mirenlepee](https://github.com/Mirenlepee)     | MQTT broker, sensor daemon, InfluxDB ingestion, Grafana dashboards, Pi health, analytics, boot services |
| Lucas Echeverria       | [lucasEcheverria](https://github.com/lucasEcheverria) | Architecture, game design and logic, SQLite layer, REST API, walk conditions, actuator rules, external data |
| Sara Regalado Aramendi | [sararegalado](https://github.com/sararegalado)  | Repository and board, backlog, CI, web UI (game, leaderboard, map, accessibility), documentation, QA and release |
| Luca                   | [luca-mix](https://github.com/luca-mix) | Raspberry Pi set-up, hardware inventory and wiring, sensor drivers and calibration, LED and buzzer tests |

The areas follow the issue assignees; the wiki has the
[full list of contributions](https://github.com/Mirenlepee/IoT_Final_Project/wiki/Team-and-contributions).

The project follows SCRUM and is managed on GitHub: the
[issues](https://github.com/Mirenlepee/IoT_Final_Project/issues) are the
backlog, each sprint is a
[milestone](https://github.com/Mirenlepee/IoT_Final_Project/milestones), and the
[project board](https://github.com/users/Mirenlepee/projects/2) tracks the
status of every item. See [CONTRIBUTING.md](CONTRIBUTING.md) for branch, commit
and pull request conventions.

| Sprint   | Dates            | Goal                                                         |
|----------|------------------|--------------------------------------------------------------|
| Sprint 1 | 3 Nov → 17 Nov   | Foundation and hardware: repository, board, backlog, architecture, sensors and actuators tested |
| Sprint 2 | 17 Nov → 3 Dec  | End-to-end functionality: at least one complete flow from sensor to storage and visualisation |
| Sprint 3 | 3 Dec → 11 Dec  | Stabilisation and delivery of the MVP (release `v1.0`)        |
