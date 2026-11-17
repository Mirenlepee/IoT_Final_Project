"""Write simulated station readings into InfluxDB, for development (#26).

The normal way to get readings is the real pipeline with simulated sensors:
the station daemon (#17, ``--mode simulated``) publishes over MQTT and Telegraf
(#18) stores them (backend/README.md). That only produces data from now on.
This script writes a whole history at once, with exactly the mapping of
docs/architecture.md (measurement sensor_reading, tags device/location/simulated,
fields temperature/humidity/light/distance), so the charts and the history
endpoint have something to show on a fresh database.

    # From backend/, with InfluxDB running (docker compose -f ../deploy/docker-compose.yml up -d)
    python scripts/seed_simulated_readings.py                # last 24 h, one point every 10 s
    python scripts/seed_simulated_readings.py --live         # then keep writing in real time
    python scripts/seed_simulated_readings.py --hours 72 --spot europa

Connection and station id come from the same settings as the API (.env).
"""

from __future__ import annotations

import argparse
import math
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from app.config import get_settings  # noqa: E402
from app.readings_store import MEASUREMENT  # noqa: E402


def simulated_values(moment: datetime, rng: random.Random) -> dict[str, float | None]:
    """Plausible readings for Bilbao in November at this moment.

    A daily cycle (warmest and brightest around 14:00 local time, roughly UTC+1)
    plus noise. Distance sometimes has no echo (None), as the real ranger does.
    """
    local_hour = (moment.hour + 1 + moment.minute / 60) % 24
    day = math.cos((local_hour - 14) / 24 * 2 * math.pi)            # 1 at 14:00, -1 at 02:00
    sun = max(0.0, math.sin((local_hour - 8) / 9.5 * math.pi))     # daylight from ~08:00 to ~17:30
    temperature = 12.5 + 4.5 * day + rng.gauss(0, 0.3)
    humidity = min(100.0, max(30.0, 80 - 12 * day + rng.gauss(0, 1.5)))
    light = max(0.0, 25_000 * sun**1.5 * rng.uniform(0.6, 1.0) + rng.gauss(0, 2))
    distance = None if rng.random() < 0.05 else max(3.0, 150 + rng.gauss(0, 8))
    return {
        "temperature": round(temperature, 1),
        "humidity": round(humidity, 1),
        "light": round(light, 1),
        "distance": None if distance is None else round(distance, 1),
    }


def to_point(moment: datetime, station: str, spot: str, values: dict[str, float | None]):
    from influxdb_client import Point, WritePrecision

    point = (
        Point(MEASUREMENT)
        .tag("device", station)
        .tag("location", spot)
        .tag("simulated", "true")
        .time(moment, WritePrecision.MS)
    )
    for field, value in values.items():
        if value is not None:  # null values are not written (docs/architecture.md)
            point = point.field(field, float(value))
    return point


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hours", type=float, default=24, help="history to write before now")
    parser.add_argument("--interval", type=float, default=10, help="seconds between points (daemon: 10)")
    parser.add_argument("--spot", default="dona-casilda", help="spot id (tag location)")
    parser.add_argument("--live", action="store_true", help="keep writing one point per interval")
    parser.add_argument("--seed", type=int, default=None, help="random seed, for repeatable data")
    args = parser.parse_args()

    from influxdb_client import InfluxDBClient
    from influxdb_client.client.write_api import SYNCHRONOUS

    settings = get_settings()
    rng = random.Random(args.seed)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    step = timedelta(seconds=args.interval)
    count = int(args.hours * 3600 / args.interval)

    with InfluxDBClient(url=settings.influxdb_url, token=settings.influxdb_token, org=settings.influxdb_org) as client:
        write = client.write_api(write_options=SYNCHRONOUS)
        points = [
            to_point(moment, settings.station_id, args.spot, simulated_values(moment, rng))
            for moment in (now - step * i for i in range(count, 0, -1))
        ]
        for start in range(0, len(points), 5000):  # batches keep each request small
            write.write(bucket=settings.influxdb_bucket, record=points[start:start + 5000])
        print(f"wrote {len(points)} points for {settings.station_id} @ {args.spot} "
              f"({args.hours:g} h, every {args.interval:g} s) into {settings.influxdb_bucket}")

        while args.live:
            moment = datetime.now(timezone.utc)
            values = simulated_values(moment, rng)
            write.write(bucket=settings.influxdb_bucket,
                        record=to_point(moment, settings.station_id, args.spot, values))
            print(f"{moment:%H:%M:%S} {values}")
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
