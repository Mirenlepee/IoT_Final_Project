"""One JSON error format for every error the API returns (docs/api-contract.md).

    {
      "error": {
        "code": "invalid_guess",
        "message": "temperature: the guess must be a multiple of 0.5",
        "details": {"min": -20, "max": 50, "step": 0.5},
        "request_id": "4f1c2a9b03de"
      }
    }

``code`` is stable and the UI switches on it; ``message`` is English for logs
and developers (the UI shows its own wording); ``details`` is an optional
object whose keys depend on the code. ``request_id`` is an extra field of this
API (the contract allows optional fields): it is also in the ``X-Request-ID``
header and in the log line of the request.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.readings_store import ReadingsUnavailable
from game import InvalidGuessError
from storage import InvalidStateError, NotFoundError

log = logging.getLogger("api.errors")

HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    410: "gone",
    422: "validation_error",
    500: "internal_error",
    503: "service_unavailable",
}


class ApiError(Exception):
    """An error with its own stable ``code``, raised by the endpoints."""

    def __init__(self, status: int, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Schema of every error, shown in the OpenAPI docs."""

    error: ErrorBody


# Error responses that several endpoints share, for `responses=` in the OpenAPI document.
READINGS_UNAVAILABLE = {
    503: {"model": ErrorResponse, "description": "`readings_unavailable`: the readings database "
                                                 "(InfluxDB) cannot be reached. The game keeps working"},
}


def error_response(request: Request, status: int, message: str, code: str | None = None,
                   details: dict[str, Any] | None = None) -> JSONResponse:
    body = ErrorBody(
        code=code or HTTP_CODES.get(status, "error"),
        message=message,
        details=details,
        request_id=getattr(request.state, "request_id", None),
    )
    # details is optional in the contract: leave it out instead of sending null.
    return JSONResponse(status_code=status, content={"error": body.model_dump(exclude_none=True)})


def install_error_handlers(app: FastAPI) -> None:
    """Map framework and domain errors to the common format."""

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return error_response(request, exc.status, exc.message, code=exc.code, details=exc.details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error_response(request, exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # loc is e.g. ("body", "nickname"): drop where it came from, keep the field path.
        errors = [
            {"field": ".".join(str(p) for p in err["loc"][1:]) or str(err["loc"][0]), "message": err["msg"]}
            for err in exc.errors()
        ]
        # The contract's {"field": ...}, plus every invalid field for developers.
        details = {"field": errors[0]["field"], "errors": errors} if errors else None
        return error_response(request, 422, "the request is not valid", details=details)

    # Domain errors of the game logic (#23) and the database (#24), so the
    # endpoints can just let them propagate.
    @app.exception_handler(NotFoundError)
    async def not_found(request: Request, exc: NotFoundError):
        return error_response(request, 404, f"not found: {exc}")

    @app.exception_handler(InvalidStateError)
    async def conflict(request: Request, exc: InvalidStateError):
        return error_response(request, 409, str(exc))

    @app.exception_handler(InvalidGuessError)
    async def invalid_guess(request: Request, exc: InvalidGuessError):
        return error_response(request, 422, str(exc), code="invalid_guess")

    @app.exception_handler(ReadingsUnavailable)
    async def readings_unavailable(request: Request, exc: ReadingsUnavailable):
        # The game keeps working without InfluxDB; only the readings endpoints fail.
        return error_response(request, 503, "the readings database (InfluxDB) is not available",
                              code="readings_unavailable")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        # The traceback goes to the log, never to the client.
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return error_response(request, 500, "internal error, see the server log")
