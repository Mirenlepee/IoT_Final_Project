"""API configuration, read from environment variables and the ``.env`` file.

Every variable is documented in ``.env.example`` at the repository root.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # The repository's .env (shared with Docker Compose), then backend/.env if any.
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds InfluxDB/Grafana variables for Compose
    )

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"
    # Origins allowed to call the API from a browser. The web UI served by the
    # API itself (#28) is same-origin and does not need CORS; this is for a UI
    # served from another port during development.
    cors_origins: list[str] = Field(
        default=["http://localhost:5500", "http://127.0.0.1:5500", "http://localhost:5173"]
    )

    game_db_path: str = "/var/lib/nature-guess/game.db"

    # InfluxDB (deploy/docker-compose.yml): /health and the readings endpoints (#26).
    # The defaults are the development values of the Compose file.
    influxdb_url: str = "http://localhost:8086"
    influxdb_token: str = "nature-guess-dev-token"
    influxdb_org: str = "nature-guess"
    influxdb_bucket: str = "sensor-data"

    # Station whose readings the API serves (tag `device` in InfluxDB).
    # The simulated daemon and scripts/seed_simulated_readings.py use the same id.
    station_id: str = "station-01"
    # /api/readings/latest looks this far back; older data counts as "no readings".
    readings_latest_window_h: int = 24
    # A value older than this is "stale" and not used for /api/conditions.
    # The daemon publishes every 10 s (docs/architecture.md), so 5 min means it stopped.
    readings_stale_after_s: int = 300

    # Local MQTT broker (deploy/docker-compose.yml), the same variables as the
    # station daemon (#17). /health checks that it accepts connections.
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883

    # Spot where the station is installed now (id of the spots table, #24).
    # New sessions are played here and `scope=spot` of the leaderboard means it.
    spot_id: str = "dona-casilda"
    # Only when the MQTT broker is unreachable (a laptop without Docker): the
    # real value of a guess is then the newest InfluxDB reading if it is at
    # most this old; otherwise the round is void (app/measure.py).
    game_max_reading_age_s: int = 60
    mqtt_username: str | None = None
    mqtt_password: str | None = None

    # Third-party data (#37): Open-Meteo forecast and Open Data Euskadi air quality, no
    # API key needed. 0 turns it off (the UI then hides those blocks). A slow source is
    # given up after this many seconds; the game never waits for it.
    external_data: bool = True
    external_timeout_s: float = 5.0

    # The web UI (#28) is served by the API at "/". Empty disables it.
    frontend_dir: str = str(REPO_ROOT / "frontend")


@lru_cache
def get_settings() -> Settings:
    """The settings, read once. Tests override them with ``create_app(settings)``."""
    return Settings()
