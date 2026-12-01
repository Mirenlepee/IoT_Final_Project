"""Back up the game database and keep the most recent copies.

    python -m storage.backup --dest /var/backups/nature-guess --keep 14

Uses SQLite's online backup, so it is safe while the API is running.

DEPENDENCY(#40): nothing runs this yet. The systemd/cron issue must add a daily
job on the Pi, for example in the crontab of the `station` user:

    15 3 * * *  cd /opt/nature-guess/app/backend && GAME_DB_PATH=/var/lib/nature-guess/game.db \
                /opt/nature-guess/venv/bin/python -m storage.backup --dest /var/backups/nature-guess
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .db import backup, connect, db_path_from_env, utc_now

PREFIX = "game-"


def backup_and_rotate(db: str, dest: Path, keep: int) -> tuple[Path, list[Path]]:
    """Write ``game-YYYYMMDD-HHMMSS.db`` in ``dest`` and delete all but the newest ``keep``."""
    conn = connect(db)
    try:
        target = backup(conn, dest / f"{PREFIX}{utc_now():%Y%m%d-%H%M%S}.db")
    finally:
        conn.close()
    copies = sorted(dest.glob(f"{PREFIX}*.db"))  # the name sorts by date
    removed = copies[:-keep] if keep > 0 else []
    for old in removed:
        old.unlink()
    return target, removed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default=db_path_from_env(), help="database file (default: GAME_DB_PATH)")
    parser.add_argument("--dest", type=Path, default=Path("/var/backups/nature-guess"))
    parser.add_argument("--keep", type=int, default=14, help="number of copies to keep")
    args = parser.parse_args()
    target, removed = backup_and_rotate(args.db, args.dest, args.keep)
    print(f"backup written to {target}; {len(removed)} old copies removed")


if __name__ == "__main__":
    main()
