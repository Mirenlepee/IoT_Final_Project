"""Read the station telemetry from InfluxDB (#26).

The data model is the one of docs/architecture.md: measurement
``sensor_reading``, tags ``device`` (station id), ``location`` (spot id) and
``simulated``, fields ``temperature``, ``humidity``, ``light``, ``distance``.

The endpoints only use the small ``ReadingsStore`` interface, so the tests run
against a fake store and InfluxDB can be replaced without touching them.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from storage import to_iso

log = logging.getLogger("api.readings")

MEASUREMENT = "sensor_reading"
# Unit texts of docs/api-contract.md ("Conventions").
UNITS = {"temperature": "°C", "humidity": "% RH", "light": "lux", "distance": "cm"}
SENSORS = tuple(UNITS)
# Aggregation windows accepted by the history endpoint (Flux durations).
WINDOWS = ("1m", "5m", "10m", "30m", "1h", "6h", "1d")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class ReadingsUnavailable(RuntimeError):
    """InfluxDB could not be queried (down, wrong token, timeout)."""


@dataclass(frozen=True)
class LatestValue:
    sensor: str
    value: float
    ts: datetime
    spot_id: str | None
    simulated: bool


@dataclass(frozen=True)
class HistoryRow:
    ts: datetime
    values: dict[str, float | None]


class ReadingsStore(Protocol):
    def latest(self, station: str, since: datetime) -> dict[str, LatestValue]:
        """Last value of each sensor of the station since ``since`` (sensors without data are absent)."""
        ...

    def history(
        self,
        station: str,
        start: datetime,
        stop: datetime,
        sensors: tuple[str, ...],
        every: str | None,
        after: datetime | None,
        limit: int,
    ) -> list[HistoryRow]:
        """Rows in ``[start, stop)``, oldest first, only after ``after`` if given, at most ``limit``."""
        ...

    def latest_by_spot(self, since: datetime) -> dict[str, dict[str, LatestValue]]:
        """Last value of each sensor at each spot since ``since`` (#34).

        Keyed by spot id (tag ``location``), whichever station wrote it; a spot
        or a sensor without data is absent.
        """
        ...

    def daily(self, spot: str, start: datetime, stop: datetime) -> list[dict[str, Any]]:
        """Raw sensor values for ``spot`` in the half-open interval ``[start, stop)``."""
        ...

    def close(self) -> None: ...


# --- Flux queries ------------------------------------------------------------------------
# InfluxDB OSS 2.x has no parameterised queries, so values are put into the Flux
# text. Every value is validated first (sensor and window from fixed lists, the
# station a slug) and strings are quoted with json.dumps, which escapes quotes
# and backslashes the way Flux string literals expect.


def _flux_time(moment: datetime) -> str:
    return f"time(v: {json.dumps(to_iso(moment))})"


def _check(station: str, sensors: tuple[str, ...], every: str | None = None) -> None:
    if not SLUG.match(station):
        raise ValueError(f"invalid station id: {station!r}")
    if not sensors or any(s not in SENSORS for s in sensors):
        raise ValueError(f"invalid sensors: {sensors!r}")
    if every is not None and every not in WINDOWS:
        raise ValueError(f"invalid window: {every!r}")


def _base(bucket: str, station: str, start: datetime, stop: datetime | None, sensors: tuple[str, ...]) -> str:
    stop_arg = f", stop: {_flux_time(stop)}" if stop else ""
    fields = " or ".join(f"r._field == {json.dumps(s)}" for s in sensors)
    return (
        f"from(bucket: {json.dumps(bucket)})\n"
        f"  |> range(start: {_flux_time(start)}{stop_arg})\n"
        f"  |> filter(fn: (r) => r._measurement == {json.dumps(MEASUREMENT)} and r.device == {json.dumps(station)})\n"
        f"  |> filter(fn: (r) => {fields})\n"
    )


def latest_query(bucket: str, station: str, since: datetime) -> str:
    _check(station, SENSORS)
    return _base(bucket, station, since, None, SENSORS) + (
        "  |> last()\n"
        # One table per series (tag set); keep the newest per field.
        '  |> group(columns: ["_field"])\n'
        '  |> sort(columns: ["_time"], desc: true)\n'
        "  |> limit(n: 1)\n"
    )


def latest_by_spot_query(bucket: str, since: datetime) -> str:
    """The newest value of each sensor at every spot, for the map (#34)."""
    fields = " or ".join(f"r._field == {json.dumps(s)}" for s in SENSORS)
    return (
        f"from(bucket: {json.dumps(bucket)})\n"
        f"  |> range(start: {_flux_time(since)})\n"
        f"  |> filter(fn: (r) => r._measurement == {json.dumps(MEASUREMENT)})\n"
        f"  |> filter(fn: (r) => {fields})\n"
        "  |> last()\n"
        # One table per series (tag set, so also per station and `simulated`);
        # keep the newest per spot and field.
        '  |> group(columns: ["location", "_field"])\n'
        '  |> sort(columns: ["_time"], desc: true)\n'
        "  |> limit(n: 1)\n"
    )


def history_query(
    bucket: str,
    station: str,
    start: datetime,
    stop: datetime,
    sensors: tuple[str, ...],
    every: str | None,
    after: datetime | None,
    limit: int,
) -> str:
    _check(station, sensors, every)
    query = _base(bucket, station, start, stop, sensors)
    # Merge the series of each field (e.g. a spot change) into one.
    query += '  |> group(columns: ["_field"])\n'
    if every:
        query += f"  |> aggregateWindow(every: {every}, fn: mean, createEmpty: false)\n"
    if after:
        query += f"  |> filter(fn: (r) => r._time > {_flux_time(after)})\n"
    query += (
        "  |> group()\n"
        '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
        '  |> sort(columns: ["_time"])\n'
        f"  |> limit(n: {int(limit)})\n"
    )
    return query


def daily_query(bucket: str, spot: str, start: datetime, stop: datetime) -> str:
    if not SLUG.match(spot):
        raise ValueError(f"invalid spot id: {spot!r}")
    fields = " or ".join(f"r._field == {json.dumps(sensor)}" for sensor in SENSORS)
    return (
        f"from(bucket: {json.dumps(bucket)})\n"
        f"  |> range(start: {_flux_time(start)}, stop: {_flux_time(stop)})\n"
        f"  |> filter(fn: (r) => r._measurement == {json.dumps(MEASUREMENT)} and "
        f"r.location == {json.dumps(spot)})\n"
        f"  |> filter(fn: (r) => {fields})\n"
        '  |> keep(columns: ["_time", "_field", "_value"])\n'
        '  |> sort(columns: ["_time"])\n'
    )


# --- InfluxDB implementation ---------------------------------------------------------------


class InfluxReadingsStore:
    """``ReadingsStore`` over the official ``influxdb-client`` (InfluxDB 2.x)."""

    def __init__(self, url: str, token: str, org: str, bucket: str, timeout_ms: int = 5000) -> None:
        from influxdb_client import InfluxDBClient

        self.bucket = bucket
        self.client = InfluxDBClient(url=url, token=token, org=org, timeout=timeout_ms)
        self.query_api = self.client.query_api()

    def _query(self, flux: str):
        try:
            return self.query_api.query(flux)
        except Exception as error:  # noqa: BLE001 - urllib3, ApiException, timeouts...
            log.warning("InfluxDB query failed: %s", error)
            raise ReadingsUnavailable(str(error)) from error

    @staticmethod
    def _latest_value(record) -> LatestValue:
        return LatestValue(
            sensor=record.get_field(),
            value=float(record.get_value()),
            ts=record.get_time(),
            spot_id=record.values.get("location"),
            simulated=str(record.values.get("simulated", "false")).lower() == "true",
        )

    def latest(self, station: str, since: datetime) -> dict[str, LatestValue]:
        result = {}
        for table in self._query(latest_query(self.bucket, station, since)):
            for record in table.records:
                result[record.get_field()] = self._latest_value(record)
        return result

    def latest_by_spot(self, since: datetime) -> dict[str, dict[str, LatestValue]]:
        result: dict[str, dict[str, LatestValue]] = {}
        for table in self._query(latest_by_spot_query(self.bucket, since)):
            for record in table.records:
                value = self._latest_value(record)
                if value.spot_id:  # points written without a location belong to no spot
                    result.setdefault(value.spot_id, {})[value.sensor] = value
        return result

    def history(self, station, start, stop, sensors, every, after, limit) -> list[HistoryRow]:
        flux = history_query(self.bucket, station, start, stop, sensors, every, after, limit)
        rows = []
        for table in self._query(flux):
            for record in table.records:
                rows.append(
                    HistoryRow(
                        ts=record.get_time().astimezone(timezone.utc),
                        values={s: _number(record.values.get(s), averaged=every is not None) for s in sensors},
                    )
                )
        return rows

    def daily(self, spot: str, start: datetime, stop: datetime) -> list[dict[str, Any]]:
        rows = []
        for table in self._query(daily_query(self.bucket, spot, start, stop)):
            for record in table.records:
                rows.append({
                    "_time": record.get_time().astimezone(timezone.utc),
                    "_field": record.get_field(),
                    "_value": record.get_value(),
                })
        return rows

    def close(self) -> None:
        self.client.close()


def _number(value, averaged: bool = False) -> float | None:
    """Averages are rounded to 2 decimals: more is noise, not precision."""
    if value is None:
        return None
    return round(float(value), 2) if averaged else float(value)
