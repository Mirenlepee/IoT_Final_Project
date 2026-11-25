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
- Portable power and outdoor operation.
- Data visualization and monitoring.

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
| Backend (REST API)                    | Planned   | —                                    |
| Frontend (web UI)                     | Planned   | —                                    |

Configuration values (passwords, tokens) live in a local `.env` file that is
never committed. Copy [`.env.example`](.env.example) to `.env` and adjust it.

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
