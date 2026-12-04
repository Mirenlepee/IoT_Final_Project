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

## Automatic boot on Raspberry Pi

After running `station/scripts/provision_pi.sh`, copy `.env.example` to
`/etc/nature-guess/nature-guess.env` and replace the `change-me` credentials.
Then run the installer as root:

```bash
sudo deploy/install.sh
```

The installer enables systemd units for Docker Compose, the station daemon and
the REST API. It also installs a daily SQLite online backup at 02:17 with
14-day retention, weekly journald vacuuming, and log rotation for the backup
job. The backup uses the existing `python -m storage.backup` command and writes
to `/var/backups/nature-guess`.

Check services and logs after installation or reboot:

```bash
systemctl --no-pager --full status nature-guess-stack nature-guess-station nature-guess-api
journalctl -u nature-guess-stack -u nature-guess-station -u nature-guess-api -b
```

The actual boot sequence and power-cycle recovery still need verification on
the Raspberry Pi.
