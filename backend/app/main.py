"""Entry point of the API: ``uvicorn app.main:app`` (run from backend/).

``create_app()`` builds the application; tests call it with their own settings.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import Settings, get_settings
from app.errors import ErrorResponse, install_error_handlers
from app.logging_setup import configure_logging, install_request_logging
from app.routers import health
from storage import GameRepository, connect

DESCRIPTION = """
REST API of **Geo-Adventure "Nature Guess"**: the game, the station readings
and the walk conditions. Architecture: `docs/architecture.md`.

Every error has the same JSON shape (`ErrorResponse` below), with a stable
`code` for the UI and the `request_id` that also appears in the server log and
in the `X-Request-ID` response header.
"""

TAGS = [
    {"name": "health", "description": "Is the API up, and can it reach its dependencies?"},
    # DEPENDENCY(#26, #27): add the "readings" and "game" tags with their routers.
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # One SQLite connection for the whole process (WAL mode, see storage/db.py).
        app.state.db = connect(settings.game_db_path)
        app.state.repo = GameRepository(app.state.db)
        try:
            yield
        finally:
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
    # DEPENDENCY(#26, #27): app.include_router(readings.router, prefix="/api")
    #                       app.include_router(game.router, prefix="/api")
    # The web UI (#28) at "/". Mounted last, so /api, /docs and /health win.
    if settings.frontend_dir and Path(settings.frontend_dir, "index.html").exists():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
    return app


app = create_app()
