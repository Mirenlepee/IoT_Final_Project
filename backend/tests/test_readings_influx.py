"""Integration test of InfluxReadingsStore against a real InfluxDB (#26).

Skipped unless NG_TEST_INFLUXDB_URL points to a running InfluxDB 2.x, e.g.:

    docker compose -f ../deploy/docker-compose.yml up -d
    NG_TEST_INFLUXDB_URL=http://localhost:8086 pytest tests/test_readings_influx.py

Token, org and bucket default to the development values of the Compose file
(override with NG_TEST_INFLUXDB_TOKEN / _ORG / _BUCKET). Each run writes under a
random station id, so it never mixes with other data.
"""

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

URL = os.environ.get("NG_TEST_INFLUXDB_URL")
pytestmark = pytest.mark.skipif(not URL, reason="NG_TEST_INFLUXDB_URL not set (no InfluxDB to test against)")

TOKEN = os.environ.get("NG_TEST_INFLUXDB_TOKEN", "nature-guess-dev-token")
ORG = os.environ.get("NG_TEST_INFLUXDB_ORG", "nature-guess")
BUCKET = os.environ.get("NG_TEST_INFLUXDB_BUCKET", "sensor-data")


@pytest.fixture(scope="module")
def seeded():
    from influxdb_client import InfluxDBClient, Point, WritePrecision
    from influxdb_client.client.write_api import SYNCHRONOUS

    station = f"it-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    start = now - timedelta(minutes=30)
    with InfluxDBClient(url=URL, token=TOKEN, org=ORG) as client:
        write = client.write_api(write_options=SYNCHRONOUS)
        points = []
        for i in range(30):  # one point per minute; distance missing every 5th minute
            point = (Point("sensor_reading").tag("device", station).tag("location", "test-spot")
                     .tag("simulated", "true").time(start + timedelta(minutes=i), WritePrecision.MS)
                     .field("temperature", 10.0 + i).field("humidity", 70.0).field("light", 100.0 * i))
            if i % 5:
                point = point.field("distance", 150.0)
            points.append(point)
        write.write(bucket=BUCKET, record=points)
    return station, start, now


@pytest.fixture
def store():
    from app.readings_store import InfluxReadingsStore

    influx = InfluxReadingsStore(URL, TOKEN, ORG, BUCKET)
    yield influx
    influx.close()


def test_latest_from_influxdb(store, seeded):
    station, start, now = seeded
    latest = store.latest(station, now - timedelta(hours=1))
    assert latest["temperature"].value == 39.0
    assert latest["temperature"].spot_id == "test-spot"
    assert latest["temperature"].simulated is True
    assert latest["distance"].ts == start + timedelta(minutes=29)  # minute 29 has a distance (29 % 5 != 0)


def test_latest_by_spot_from_influxdb(store, seeded):
    _, start, now = seeded
    by_spot = store.latest_by_spot(now - timedelta(hours=1))
    values = by_spot["test-spot"]  # the bucket may hold other spots too: look only at ours
    assert values["temperature"].value == 39.0
    assert values["temperature"].spot_id == "test-spot"
    assert values["temperature"].simulated is True
    assert values["distance"].ts == start + timedelta(minutes=29)


def test_history_raw_paged_and_with_gaps(store, seeded):
    station, start, now = seeded
    first = store.history(station, start, now, ("temperature", "distance"), None, None, 10)
    assert [r.values["temperature"] for r in first] == [10.0 + i for i in range(10)]
    assert first[0].values["distance"] is None and first[1].values["distance"] == 150.0
    rest = store.history(station, start, now, ("temperature",), None, first[-1].ts, 100)
    assert len(rest) == 20 and rest[0].ts > first[-1].ts


def test_history_aggregated(store, seeded):
    station, start, now = seeded
    rows = store.history(station, start, now, ("temperature",), "10m", None, 100)
    assert 3 <= len(rows) <= 4  # windows aligned to the clock
    assert all(r.values["temperature"] == round(r.values["temperature"], 2) for r in rows)


def test_unknown_station_has_no_data(store, seeded):
    assert store.latest("no-such-station", datetime.now(timezone.utc) - timedelta(hours=1)) == {}
