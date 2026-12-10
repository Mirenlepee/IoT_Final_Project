"""Tests of the API skeleton (#25): health, error format, CORS, logging, OpenAPI."""

import json
import logging
from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel
from starlette.routing import Mount

from app.config import Settings
from app.export_openapi import openapi_json
from app.main import create_app
from game import InvalidGuessError
from storage import InvalidStateError, NotFoundError

UI_ORIGIN = "http://localhost:5500"


def make_settings(tmp_path, **overrides):
    values = {
        "game_db_path": str(tmp_path / "game.db"),
        "influxdb_url": "",  # not configured: tests never depend on a running InfluxDB
        "mqtt_host": "",     # same for the MQTT broker
        "cors_origins": [UI_ORIGIN],
        "log_level": "INFO",
    }
    return Settings(_env_file=None, **{**values, **overrides})


def add_test_routes(app):
    """Routes that raise each kind of error, to test the common format."""
    router = APIRouter()

    class Body(BaseModel):
        nickname: str
        difficulty: int

    @router.post("/_test/validate")
    def validate(body: Body):
        return body

    @router.get("/_test/not-found")
    def not_found():
        raise NotFoundError("session 42")

    @router.get("/_test/conflict")
    def conflict():
        raise InvalidStateError("session 42 is finished")

    @router.get("/_test/guess")
    def guess():
        raise InvalidGuessError("temperature: the guess must be between -20 and 50")

    @router.get("/_test/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    app.include_router(router)
    # create_app mounts the web UI at "/" last; keep it last so it does not shadow these.
    mounts = [r for r in app.router.routes if isinstance(r, Mount)]
    for mount in mounts:
        app.router.routes.remove(mount)
        app.router.routes.append(mount)


@pytest.fixture
def client(tmp_path):
    app = create_app(make_settings(tmp_path))
    add_test_routes(app)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


# --- /health ------------------------------------------------------------------------------


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "1.0.0"
    assert body["checks"]["database"] == {"status": "ok", "detail": "schema version 2"}
    assert body["checks"]["influxdb"]["status"] == "not_configured"
    assert body["checks"]["mqtt"]["status"] == "not_configured"


def test_health_degraded_when_the_mqtt_broker_is_down(tmp_path):
    settings = make_settings(tmp_path, mqtt_host="127.0.0.1", mqtt_port=9)  # nothing listens there
    with TestClient(create_app(settings)) as test_client:
        body = test_client.get("/health").json()
    assert body["status"] == "degraded"
    assert body["checks"]["mqtt"]["status"] == "down"


def test_health_mqtt_ok_when_the_broker_accepts_connections(tmp_path):
    import socket

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    try:
        settings = make_settings(tmp_path, mqtt_host="127.0.0.1", mqtt_port=server.getsockname()[1])
        with TestClient(create_app(settings)) as test_client:
            assert test_client.get("/health").json()["checks"]["mqtt"]["status"] == "ok"
    finally:
        server.close()


def test_health_degraded_when_influxdb_is_down(tmp_path):
    settings = make_settings(tmp_path, influxdb_url="http://127.0.0.1:9")  # nothing listens there
    with TestClient(create_app(settings)) as test_client:
        response = test_client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["influxdb"]["status"] == "down"


def test_health_down_when_the_database_fails(client):
    client.app.state.db.close()  # simulate a broken database
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "down"
    assert response.json()["checks"]["database"]["status"] == "down"


def test_database_file_is_created_and_migrated(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))):
        pass
    assert (tmp_path / "game.db").exists()


# --- Common error format ----------------------------------------------------------------------


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    # docs/api-contract.md: code and message always; details only when there are any.
    assert {"code", "message", "request_id"} <= set(error) <= {"code", "message", "details", "request_id"}
    assert error["code"] == code
    assert error["request_id"]
    return error


def test_unknown_route_is_404_in_the_common_format(client):
    assert_error(client.get("/nope"), 404, "not_found")


def test_wrong_method_is_405(client):
    assert_error(client.delete("/health"), 405, "method_not_allowed")


def test_validation_error_lists_the_fields(client):
    error = assert_error(client.post("/_test/validate", json={"difficulty": "hard"}), 422, "validation_error")
    assert error["details"]["field"] in {"nickname", "difficulty"}
    assert {e["field"] for e in error["details"]["errors"]} == {"nickname", "difficulty"}


def test_domain_errors_are_mapped(client):
    assert_error(client.get("/_test/not-found"), 404, "not_found")
    assert_error(client.get("/_test/conflict"), 409, "conflict")
    error = assert_error(client.get("/_test/guess"), 422, "invalid_guess")
    assert "between -20 and 50" in error["message"]


def test_unexpected_error_hides_internals(client, caplog):
    with caplog.at_level(logging.ERROR, logger="api.errors"):
        error = assert_error(client.get("/_test/boom"), 500, "internal_error")
    assert "secret" not in error["message"]
    assert "secret internal detail" in caplog.text  # but it is in the log


# --- Request id and logging ------------------------------------------------------------------------


def test_request_id_is_returned_and_reused(client):
    generated = client.get("/health").headers["X-Request-ID"]
    assert generated
    assert client.get("/health", headers={"X-Request-ID": "abc123"}).headers["X-Request-ID"] == "abc123"
    error = client.get("/nope", headers={"X-Request-ID": "xyz789"}).json()["error"]
    assert error["request_id"] == "xyz789"


def test_every_request_is_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="api.requests"):
        client.get("/health", headers={"X-Request-ID": "log-me"})
        client.get("/nope")
    lines = [r.getMessage() for r in caplog.records if r.name == "api.requests"]
    assert lines[0].startswith("GET /health -> 200 (")
    assert lines[0].endswith("[log-me]")
    assert lines[1].startswith("GET /nope -> 404")


# --- CORS -------------------------------------------------------------------------------------------------


def test_cors_allows_the_configured_ui_origin(client):
    response = client.options(
        "/health", headers={"Origin": UI_ORIGIN, "Access-Control-Request-Method": "GET"}
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == UI_ORIGIN


def test_cors_rejects_other_origins(client):
    response = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers


# --- OpenAPI ----------------------------------------------------------------------------------------------


def test_docs_and_openapi_are_served(client):
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()
    spec = client.get("/openapi.json").json()
    assert spec["info"]["title"] == "Nature Guess API"
    assert "/health" in spec["paths"]
    assert "ErrorResponse" in spec["components"]["schemas"]


def test_openapi_can_be_exported_without_a_server():
    spec = json.loads(openapi_json())
    assert "/health" in spec["paths"]


def test_committed_openapi_document_is_up_to_date():
    """docs/openapi.json (#43) is what the grader and the wiki read: it must be the
    document the code generates today."""
    committed = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
    assert committed.read_text(encoding="utf-8") == openapi_json(), (
        "docs/openapi.json is out of date. From backend/ run: "
        "python -m app.export_openapi ../docs/openapi.json"
    )


def test_every_endpoint_is_fully_documented():
    """Summary, description, every parameter described, an example of the answer and the
    shared error format. An endpoint added without them fails here."""
    spec = json.loads(openapi_json())
    schemas = spec["components"]["schemas"]
    missing = []
    for path, operations in spec["paths"].items():
        for method, op in operations.items():
            where = f"{method.upper()} {path}"
            for field in ("summary", "description"):
                if not op.get(field):
                    missing.append(f"{where}: no {field}")
            for parameter in op.get("parameters", []):
                if not parameter.get("description"):
                    missing.append(f"{where}: parameter `{parameter['name']}` has no description")
            for status, response in op["responses"].items():
                content = response.get("content", {}).get("application/json")
                if status.startswith("2") and content:
                    schema = content["schema"]
                    schema = schemas[schema["$ref"].rsplit("/", 1)[-1]] if "$ref" in schema else schema
                    if not (schema.get("examples") or content.get("example") or content.get("examples")):
                        missing.append(f"{where}: the {status} answer has no example")
            if "default" not in op["responses"]:
                missing.append(f"{where}: no error format")
    assert not missing, "\n".join(missing)


def test_endpoints_that_read_influxdb_document_the_503():
    spec = json.loads(openapi_json())
    for path in ("/api/readings/latest", "/api/readings", "/api/conditions", "/api/reports/daily"):
        assert "503" in spec["paths"][path]["get"]["responses"], path


# --- Configuration ---------------------------------------------------------------------------------------------


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("GAME_DB_PATH", "/tmp/x.db")
    monkeypatch.setenv("API_PORT", "9000")
    monkeypatch.setenv("CORS_ORIGINS", '["http://phone.local:8000"]')
    settings = Settings(_env_file=None)
    assert settings.game_db_path == "/tmp/x.db"
    assert settings.api_port == 9000
    assert settings.cors_origins == ["http://phone.local:8000"]


# --- Web UI (#28) ---------------------------------------------------------------------------------------


def test_web_ui_is_served_at_the_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "<html" in response.text.lower()
    assert client.get("/js/api.js").status_code == 200


def test_api_routes_win_over_the_web_ui(client):
    assert client.get("/health").json()["status"] in {"ok", "degraded"}
    assert client.get("/docs").status_code == 200


def test_errors_without_details_leave_the_field_out(client):
    error = client.get("/_test/conflict").json()["error"]
    assert "details" not in error
