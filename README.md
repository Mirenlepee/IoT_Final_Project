# Geo-Adventure "Nature Guess"

> Final project of *Desarrollo de Aplicaciones para Internet de las Cosas*
> (Deusto, 2026-27) — theme: **IoT for Reconnecting with Nature**.

[![CI](https://github.com/Mirenlepee/IoT_Final_Project/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mirenlepee/IoT_Final_Project/actions/workflows/ci.yml)

## Project

Geo-Adventure "Nature Guess" is a portable Raspberry Pi 5 station that turns
environmental measurements into a guessing game. It uses a Grove Base Hat,
light, temperature, humidity, and ultrasonic distance sensors, together with
an interface for players to enter their estimates.

The station is placed outdoors (park, forest). Instead of just showing the
values, it asks the player to guess them first — *How bright is it here? What is
the temperature? How far away is that tree?* — then reveals the real readings and
scores the guess. The goal is to train real nature intuition and invite repeated
visits to different outdoor spots.

The complete system includes:

- Sensor reading and validation.
- Questions, rounds, scoring, bonuses, and streaks.
- A web interface or interaction through a display and buttons.
- Local result and leaderboard storage.
- Data visualization and monitoring.

Portable power and outdoor operation were part of the idea, but they are **not in
the MVP**: the team has no battery (see the
[backlog](docs/product-backlog.md#cut-on-3-december)).

## Team

| Name                   | GitHub                                         |
|------------------------|------------------------------------------------|
| Miren Lepee            | [Mirenlepee](https://github.com/Mirenlepee)     |
| Lucas Echeverria       | [lucasEcheverria](https://github.com/lucasEcheverria) |
| Sara Regalado Aramendi | [sararegalado](https://github.com/sararegalado)  |
| Luca                   | [luca-mix](https://github.com/luca-mix) |

## Repository structure

| Folder                 | Contents                                                          |
|------------------------|-------------------------------------------------------------------|
| [`station/`](station/) | Raspberry Pi code: sensors, actuators, sensor daemon              |
| [`backend/`](backend/) | REST API, game logic and SQLite data-access layer                 |
| [`frontend/`](frontend/) | Mobile-first web UI                                             |
| [`deploy/`](deploy/)   | Docker Compose (InfluxDB + Grafana), systemd units, cron jobs     |
| [`docs/`](docs/)       | Project documentation                                             |

## Project management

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

The CI installs exactly [`requirements-ci.txt`](requirements-ci.txt), so a
check that passes here passes there. A red check on your pull request means
that one of these commands fails: run it, fix it and push again.

## How to run

> Work in progress: each part is documented here as it lands. The full
> functional description (sensors, actuators, connections, code structure) will
> be completed in the README/wiki task of Sprint 3.

| Part                                  | Status    | Instructions                         |
|---------------------------------------|-----------|--------------------------------------|
| Data visualization (InfluxDB + Grafana) | Available | [Data visualization](#data-visualization) |
| Station (Raspberry Pi)                | Available | [Raspberry Pi setup](docs/raspberry-pi-setup.md) |
| Backend (REST API)                    | Available | [Backend](backend/README.md)         |
| Frontend (web UI)                     | Available | [Web UI](frontend/README.md)         |

Configuration values (passwords, tokens) live in a local `.env` file that is
never committed. Copy [`.env.example`](.env.example) to `.env` and adjust it.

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

The repository is private, so `git clone` asks for a GitHub token or SSH key.
Without one, send the code from a laptop that has an up-to-date clone (only the
committed files travel, never `.env` or keys), then continue with
`provision_pi.sh`:

```bash
git archive main | ssh station@pi.local 'mkdir -p IoT_Final_Project && tar -x -C IoT_Final_Project'
```

### 2. Wire and check the sensors

Power the Pi off before plugging anything ([wiring](docs/hardware.md)). Run the
check with the station stopped, or the pins are busy:

| Module | Port |
|--------|------|
| Light sensor | `A0` |
| Temperature and humidity | `D22` |
| Ultrasonic ranger | `D16` |
| Red LED button | `D5` |
| Buzzer | `D18` |

```bash
/opt/nature-guess/venv/bin/python station/scripts/check_env.py --strict
```

The light, temperature and humidity, and ultrasonic lines must say `[ ok ]`.
Without a [light calibration](station/README.md#light-calibration) the lux
values are only approximate.

### 3. Start (15 minutes before, so that Grafana has a curve to show)

Three SSH terminals. Docker Compose does not read the repository's `.env` by
itself, but the API does: if the Pi has one, add `--env-file .env` to every
`docker compose` command, run from the repository root, or the two will disagree
on the InfluxDB token.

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
| Grafana (`admin` / `admin` by default) | `http://pi.local:3000/d/nature-guess?from=now-15m&to=now&refresh=10s` |
| API documentation | `http://pi.local:8000/docs` |

If `pi.local` does not resolve (common on phones), run `hostname -I` on the Pi
and use that address.

Play the demo with **one phone**: the station answers one measurement at a time,
so several guesses sent together could arrive too late and count as no reading.

**Network:** do not count on the university Wi-Fi, which may not let devices see
each other. Use a phone's hotspot: it also gives the Pi internet to set its
clock. Teach it to the Pi beforehand:

```bash
sudo nmcli connection add type wifi ifname wlan0 con-name demo ssid '<hotspot-name>' \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk '<hotspot-password>'
```

### 5. Show the actuators

Cover the light sensor with a hand: after about 10 s the LED turns on and the
buzzer beeps twice ([rules](docs/actuator-rules.md)). The same beep sounds at
most once every 10 minutes, so **restart the station after rehearsing**.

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

## Data visualization

This part of the project validates environmental data visualization with
InfluxDB and Grafana. It currently uses simulated data to validate the flow:

**simulated data -> InfluxDB -> Grafana**

The data can later come from sensors connected to the Raspberry Pi. This
configuration is only one component of the complete project, not a standalone
application.

### Requirements

- Docker Desktop on Windows/macOS, or Docker Engine and Compose on Linux.

### Start visualization

From the repository root:

```bash
docker compose -f deploy/docker-compose.yml up -d
docker compose -f deploy/docker-compose.yml ps
```

To use your own values from `.env`, pass it explicitly (Compose only loads a
`.env` that sits next to the compose file):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d
```

Open:

- Grafana: <http://localhost:3000>
- InfluxDB: <http://localhost:8086>

Local credentials:

```text
Grafana: admin / admin
InfluxDB: admin / adminadmin
```

In Grafana, select **Dashboards > Nature Guess > Nature Guess - Sensor Data**.

### Stop or restart

```bash
docker compose -f deploy/docker-compose.yml down
docker compose -f deploy/docker-compose.yml up -d
```

To also delete the local data and start from scratch:

```bash
docker compose -f deploy/docker-compose.yml down -v
docker compose -f deploy/docker-compose.yml up -d
```

### Main files

- [`deploy/docker-compose.yml`](deploy/docker-compose.yml): InfluxDB, Grafana, and sample
  data import services.
- [`deploy/influxdb/sample-data.lp`](deploy/influxdb/sample-data.lp): simulated data.
- [`deploy/grafana/dashboards/nature-guess.json`](deploy/grafana/dashboards/nature-guess.json):
  dashboard definition.

The real sensors should later send measurements using the `sensor_reading`
measurement and the `temperature`, `humidity`, `light`, and `distance` fields.
