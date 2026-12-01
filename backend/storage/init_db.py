"""Create or migrate the game database and load the play spots.

    # Uses GAME_DB_PATH (default /var/lib/nature-guess/game.db)
    python -m storage.init_db
    python -m storage.init_db --db data/game.db --seed-spots storage/seed/spots.json

Safe to run again: migrations already applied are skipped and spots are
updated in place. Run it from backend/.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .db import connect, db_path_from_env, schema_version
from .repository import GameRepository, Spot

DEFAULT_SEED = Path(__file__).with_name("seed") / "spots.json"


def load_spots(path: Path) -> list[Spot]:
    """Spots from a JSON list of {id, name, lat, lon, osm_id?}."""
    return [Spot(**item) for item in json.loads(path.read_text(encoding="utf-8"))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default=db_path_from_env(), help="database file (default: GAME_DB_PATH)")
    parser.add_argument("--seed-spots", type=Path, default=DEFAULT_SEED, help="JSON file with the spots")
    args = parser.parse_args()

    conn = connect(args.db)
    repo = GameRepository(conn)
    spots = load_spots(args.seed_spots)
    for spot in spots:
        repo.upsert_spot(spot)
    print(f"{args.db}: schema version {schema_version(conn)}, {len(repo.list_spots())} spots")
    conn.close()


if __name__ == "__main__":
    main()
