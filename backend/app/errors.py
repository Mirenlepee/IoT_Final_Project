"""One JSON error format for every error the API returns.

    {
      "error": {
        "code": "not_found",
        "message": "session 42",
        "details": [],
        "request_id": "4f1c..."
      }
    }

``code`` is stable and meant for the UI (to choose a message); ``message`` is
for humans and logs; ``details`` lists the invalid fields of a 422.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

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
    422: "validation_error",
    500: "internal_error",
    503: "service_unavailable",
}


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Schema of every error, shown in the OpenAPI docs."""

    error: ErrorBody


def error_response(request: Request, status: int, message: str, code: str | None = None,
                   details: list[dict] | None = None) -> JSONResponse:
    body = ErrorBody(
        code=code or HTTP_CODES.get(status, "error"),
        message=message,
        details=[ErrorDetail(**d) for d in details or []],
        request_id=getattr(request.state, "request_id", None),
    )
    return JSONResponse(status_code=status, content={"error": body.model_dump()})


def install_error_handlers(app: FastAPI) -> None:
    """Map framework and domain errors to the common format."""

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error_response(request, exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [
            # loc is e.g. ("body", "nickname"): drop where it came from, keep the field path.
            {"field": ".".join(str(p) for p in err["loc"][1:]) or str(err["loc"][0]), "message": err["msg"]}
            for err in exc.errors()
        ]
        return error_response(request, 422, "the request is not valid", details=details)

    # Domain errors of the game logic (#23) and the database (#24), so the
    # endpoints of #26/#27 can just let them propagate.
    @app.exception_handler(NotFoundError)
    async def not_found(request: Request, exc: NotFoundError):
        return error_response(request, 404, f"not found: {exc}")

    @app.exception_handler(InvalidStateError)
    async def conflict(request: Request, exc: InvalidStateError):
        return error_response(request, 409, str(exc))

    @app.exception_handler(InvalidGuessError)
    async def invalid_guess(request: Request, exc: InvalidGuessError):
        return error_response(request, 422, str(exc), code="invalid_guess")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        # The traceback goes to the log, never to the client.
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return error_response(request, 500, "internal error, see the server log")
