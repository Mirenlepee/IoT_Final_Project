"""GET /health: is the API up, and can it reach what it depends on?"""

from __future__ import annotations

import sqlite3
from typing import Literal

import httpx
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app import __version__
from storage import schema_version

router = APIRouter(tags=["health"])

CheckStatus = Literal["ok", "down", "not_configured"]


class Check(BaseModel):
    status: CheckStatus
    detail: str | None = None


class Health(BaseModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    checks: dict[str, Check]


def check_database(conn: sqlite3.Connection) -> Check:
    try:
        conn.execute("SELECT 1").fetchone()
        return Check(status="ok", detail=f"schema version {schema_version(conn)}")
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


@router.get(
    "/health",
    response_model=Health,
    summary="Health of the API and its dependencies",
    responses={503: {"model": Health, "description": "The game database is not available"}},
)
async def health(request: Request, response: Response) -> Health:
    """`ok` when everything answers. `degraded` when an optional dependency
    (InfluxDB) is down: the game still works. `down` (HTTP 503) when the game
    database is not available."""
    checks = {
        "database": check_database(request.app.state.db),
        "influxdb": await check_influxdb(request.app.state.settings.influxdb_url),
        # DEPENDENCY(#16, #17): no MQTT broker/daemon yet. Add a check here that
        # reports whether the API is connected to the broker and the retained
        # .../status of the station is "online" (docs/architecture.md).
        "mqtt": Check(status="not_configured", detail="pending #16, #17"),
    }
    if checks["database"].status == "down":
        status, response.status_code = "down", 503
    elif any(c.status == "down" for c in checks.values()):
        status = "degraded"
    else:
        status = "ok"
    return Health(status=status, version=__version__, checks=checks)
