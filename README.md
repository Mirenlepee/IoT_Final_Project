# Geo-Adventure "Nature Guess"

## Project

Geo-Adventure "Nature Guess" is a portable Raspberry Pi 5 station that turns
environmental measurements into a guessing game. It uses a Grove Base Hat,
light, temperature, humidity, and ultrasonic distance sensors, together with
an interface for players to enter their estimates.

The complete system includes:

- Sensor reading and validation.
- Questions, rounds, scoring, bonuses, and streaks.
- A web interface or interaction through a display and buttons.
- Local result and leaderboard storage.
- Portable power and outdoor operation.
- Data visualization and monitoring.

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
docker compose up -d
docker compose ps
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
docker compose down
docker compose up -d
```

To also delete the local data and start from scratch:

```bash
docker compose down -v
docker compose up -d
```

### Main files

- [`docker-compose.yml`](docker-compose.yml): InfluxDB, Grafana, and sample
  data import services.
- [`influxdb/sample-data.lp`](influxdb/sample-data.lp): simulated data.
- [`grafana/dashboards/nature-guess.json`](grafana/dashboards/nature-guess.json):
  dashboard definition.

The real sensors should later send measurements using the `sensor_reading`
measurement and the `temperature`, `humidity`, `light`, and `distance` fields.
