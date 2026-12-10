"""GET /health: is the API up, and can it reach what it depends on?"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Literal

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict

from app import __version__
from storage import GameRepository

router = APIRouter(tags=["health"])

CheckStatus = Literal["ok", "down", "not_configured"]


class Check(BaseModel):
    status: CheckStatus
    detail: str | None = None


class Health(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "status": "degraded",
        "version": "1.0.0",
        "checks": {
            "database": {"status": "ok", "detail": "schema version 1"},
            "influxdb": {"status": "ok", "detail": None},
            "mqtt": {"status": "ok", "detail": "127.0.0.1:1883"},
            "station": {"status": "down", "detail": "no status received"},
        },
    }]})

    status: Literal["ok", "degraded", "down"]
    version: str
    checks: dict[str, Check]


def check_database(repo: GameRepository) -> Check:
    try:
        return Check(status="ok", detail=f"schema version {repo.ping()}")
    except sqlite3.Error as error:
        return Check(status="down", detail=str(error))


async def check_influxdb(url: str) -> Check:
    if not url:
        return Check(status="not_configured")
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            response = await client.get(f"{url.rstrip('/')}/health")
        if response.status_code == 200:
            return Check(status="ok")
        return Check(status="down", detail=f"HTTP {response.status_code}")
    except httpx.HTTPError as error:
        return Check(status="down", detail=type(error).__name__)


async def check_mqtt(host: str, port: int) -> Check:
    """Is the broker accepting TCP connections? (Whether the station daemon is
    online is the retained .../status topic, read by the game API's MQTT client.)"""
    if not host:
        return Check(status="not_configured")
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=1.0)
        writer.close()
        return Check(status="ok", detail=f"{host}:{port}")
    except (OSError, asyncio.TimeoutError) as error:
        return Check(status="down", detail=f"{host}:{port} {type(error).__name__}")


def check_station(link) -> Check:
    """The station daemon's retained .../status, as seen by the API's MQTT link."""
    if link is None:
        return Check(status="not_configured")
    if link.station_state == "online":
        return Check(status="ok", detail="online")
    return Check(status="down", detail=link.station_state or "no status received")


@router.get(
    "/health",
    response_model=Health,
    summary="Health of the API and its dependencies",
    responses={503: {"model": Health, "description": "The game database is not available"}},
)
async def health(request: Request, response: Response) -> Health:
    """`ok` when everything answers. `degraded` when an optional dependency
    (InfluxDB, MQTT broker, station daemon) is down: the game still works, maybe
    with void rounds. `down` (HTTP 503) when the game
    database is not available."""
    checks = {
        # In a thread: it may have to wait for another request to leave the database.
        "database": await run_in_threadpool(check_database, request.app.state.repo),
        "influxdb": await check_influxdb(request.app.state.settings.influxdb_url),
        "mqtt": await check_mqtt(request.app.state.settings.mqtt_host, request.app.state.settings.mqtt_port),
        "station": check_station(getattr(request.app.state, "mqtt", None)),
    }
    if checks["database"].status == "down":
        status, response.status_code = "down", 503
    elif any(c.status == "down" for c in checks.values()):
        status = "degraded"
    else:
        status = "ok"
    return Health(status=status, version=__version__, checks=checks)
