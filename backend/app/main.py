"""Entry point of the API: ``uvicorn app.main:app`` (run from backend/).

``create_app()`` builds the application; tests call it with their own settings.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import Settings, get_settings
from app.errors import ErrorResponse, install_error_handlers
from app.external_data import ExternalData
from app.logging_setup import configure_logging, install_request_logging
from app.measure import Measurer, MqttMeasurer, ReadingsMeasurer
from app.mqtt_link import MqttLink
from app.readings_store import InfluxReadingsStore, ReadingsStore
from app.routers import external, game, health, readings, reports, spots
from storage import GameRepository, NotFoundError, connect

log = logging.getLogger("api")

DESCRIPTION = """
REST API of **Geo-Adventure "Nature Guess"**: the game, the station readings
and the walk conditions. Architecture: `docs/architecture.md`.

Every error has the same JSON shape (`ErrorResponse` below), with a stable
`code` for the UI and the `request_id` that also appears in the server log and
in the `X-Request-ID` response header.
"""

TAGS = [
    {"name": "health", "description": "Is the API up, and can it reach its dependencies?"},
    {"name": "readings", "description": "Station telemetry from InfluxDB and the walk conditions"},
    {"name": "game", "description": "Sessions, guesses and leaderboard (docs/api-contract.md). "
                                    "The real value of a question is only in the guess response"},
    {"name": "reports", "description": "Daily sensor summaries and game analytics by spot"},
    {"name": "spots", "description": "Play spots for the map: position, walk conditions and best score"},
    {"name": "external", "description": "Third-party data: official forecast and air quality of a spot. "
                                         "Never needed by the game; `null` when a source is not available"},
]


def create_app(
    settings: Settings | None = None,
    readings_store: ReadingsStore | None = None,
    measurer: Measurer | None = None,
    external_data: ExternalData | None = None,
) -> FastAPI:
    """Build the app. Tests pass their own settings, a fake ``readings_store``,
    a fake ``measurer`` (then no MQTT connection is opened) and an ``external_data``
    client with a mocked transport (they never reach the third-party services)."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # One SQLite connection for the whole process (WAL mode, see storage/db.py).
        app.state.db = connect(settings.game_db_path)
        app.state.repo = GameRepository(app.state.db)
        # The InfluxDB client connects lazily: the API starts even if InfluxDB is down.
        app.state.readings = readings_store or InfluxReadingsStore(
            settings.influxdb_url, settings.influxdb_token, settings.influxdb_org, settings.influxdb_bucket
        )
        # MQTT link to the station daemon: fresh measurements and feedback (#27).
        # It connects in the background; the API starts even if the broker is down.
        app.state.mqtt = None
        if measurer is None and settings.mqtt_host:
            try:
                app.state.mqtt = MqttLink(settings.mqtt_host, settings.mqtt_port, settings.station_id,
                                          settings.mqtt_username, settings.mqtt_password)
                app.state.mqtt.start()
            except ImportError:
                log.warning("paho-mqtt is not installed: guesses use the newest InfluxDB reading")
        fallback = ReadingsMeasurer(app.state.readings, settings.station_id,
                                    timedelta(seconds=settings.game_max_reading_age_s))
        app.state.measurer = measurer or (MqttMeasurer(app.state.mqtt, fallback) if app.state.mqtt else fallback)
        # Forecast and air quality (#37). Fetched in the background for the station's
        # spot, so the first phone that opens the map finds them already cached.
        app.state.external = external_data or ExternalData(
            enabled=settings.external_data, timeout_s=settings.external_timeout_s)
        if external_data is None:
            try:
                spot = app.state.repo.get_spot(settings.spot_id)
                app.state.external.warm_up(spot.lat, spot.lon)
            except NotFoundError:
                log.warning("spot %s is not in the database: no external data to warm up", settings.spot_id)
        try:
            yield
        finally:
            if external_data is None:
                app.state.external.close()
            if app.state.mqtt is not None:
                app.state.mqtt.stop()
            app.state.readings.close()
            app.state.db.close()

    app = FastAPI(
        title="Nature Guess API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
        # Every endpoint documents the common error format.
        responses={"default": {"model": ErrorResponse, "description": "Error (common format)"}},
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    install_request_logging(app)
    install_error_handlers(app)

    app.include_router(health.router)
    app.include_router(readings.router, prefix="/api")
    app.include_router(readings.conditions_router, prefix="/api")
    app.include_router(game.router, prefix="/api")
    app.include_router(reports.router, prefix="/api")
    app.include_router(spots.router, prefix="/api")
    app.include_router(external.router, prefix="/api")
    # The web UI (#28) at "/". Mounted last, so /api, /docs and /health win.
    if settings.frontend_dir and Path(settings.frontend_dir, "index.html").exists():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    return app


app = create_app()
