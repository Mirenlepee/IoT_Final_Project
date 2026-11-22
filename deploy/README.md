# deploy/

Deployment files: Docker Compose stacks (Mosquitto, Telegraf, InfluxDB and
Grafana), systemd units and cron jobs used to run the system on the Raspberry
Pi.

## Telemetry stack

Start the local MQTT and time-series services from the repository root:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d
```

The stack subscribes to `nature-guess/v1/+/telemetry` and writes each JSON
reading to the `sensor_reading` InfluxDB measurement:

- `device`: `station_id`
- `location`: `spot_id`
- `simulated`: `"true"` or `"false"`
- fields: `temperature`, `humidity`, `light`, `distance`

The MQTT port is bound to `127.0.0.1` so only processes on the Pi can connect.
Telegraf reaches Mosquitto over the Compose network.

## Grafana live dashboard

Grafana provisions `Nature Guess - Live Station Readings` automatically from
`deploy/grafana/dashboards/nature-guess.json`. It refreshes every 10 seconds
and shows the latest temperature, humidity, light and distance plus their
history. Use the Station and Location variables to filter the telemetry.

## Raspberry Pi health

Telegraf also subscribes to `nature-guess/v1/+/health` and stores each payload
in the `pi_health` InfluxDB measurement. The Grafana dashboard shows CPU
temperature, one-minute load, memory usage and disk usage from the same
station filter.
