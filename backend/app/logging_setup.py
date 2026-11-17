"""Logging configuration and the request-logging middleware."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request

log = logging.getLogger("api.requests")

REQUEST_ID_HEADER = "X-Request-ID"


def configure_logging(level: str) -> None:
    """One line per record, with time, level and logger name (journald adds the date)."""
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def install_request_logging(app: FastAPI) -> None:
    """Log every request (method, path, status, duration) with a request id.

    The id comes from the ``X-Request-ID`` header when the client sends one,
    otherwise it is generated. It is returned in the same header and in error
    bodies, so a player's error can be found in the log.
    """

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            log.info("%s %s -> %d (%.1f ms) [%s]", request.method, request.url.path, status,
                     elapsed_ms, request_id)
