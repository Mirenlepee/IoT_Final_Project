"""Game database (SQLite): schema, migrations, repository and backups (#24).

See the "Game database" section of docs/architecture.md.
"""

from .db import backup, connect, db_path_from_env, migrate, schema_version, to_iso
from .repository import (
    GameRepository,
    InvalidStateError,
    LeaderboardEntry,
    NotFoundError,
    Player,
    PlayerStats,
    Session,
    Spot,
    day_bounds,
    validate_nickname,
)

__all__ = [
    "GameRepository",
    "InvalidStateError",
    "LeaderboardEntry",
    "NotFoundError",
    "Player",
    "PlayerStats",
    "Session",
    "Spot",
    "backup",
    "connect",
    "day_bounds",
    "db_path_from_env",
    "migrate",
    "schema_version",
    "to_iso",
    "validate_nickname",
]
