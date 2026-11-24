"""Checks that the web UI's mock of the game API scores like backend/game.

The mock (frontend/js/mock/server.js) mirrors the rules of the game in
JavaScript so that the UI can be developed without the API. This script plays
hundreds of random games against it with Node, then replays every round through
the real ``GameSession`` and compares every field of the result and of the
session summary. If the rules change in backend/game and the mock is not
updated, this fails.

It needs Node.js (only for this check: the UI itself has no build step) and
no extra packages. From the repository root:

    python frontend/tests/check_mock_parity.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from game import Difficulty, GameSession, Question  # noqa: E402

# Fields of RoundResult that the contract returns (docs/api-contract.md).
ROUND_FIELDS = ("base_score", "hit", "whisperer", "streak", "multiplier", "bonus", "points")


def play_with_mock() -> list[dict]:
    """Random games played against the JavaScript mock, as plain dictionaries."""
    node = shutil.which("node")
    if node is None:
        sys.exit("Node.js is needed for this check (https://nodejs.org). Skipping is not a pass.")
    output = subprocess.check_output(
        [node, str(ROOT / "frontend/tests/play_mock.mjs"), str(ROOT / "frontend")],
        text=True,
        # Node warns that localStorage is unavailable; the mock handles that on purpose.
        env={**os.environ, "NODE_NO_WARNINGS": "1"},
    )
    return json.loads(output)


def main() -> int:
    games = play_with_mock()
    mismatches = 0
    rounds_checked = 0

    for game in games:
        # The mock reports the question order it drew; replaying it makes the
        # reference session ask the same questions.
        reference = GameSession(
            Difficulty(game["difficulty"]), order=[Question(q) for q in game["order"]]
        )
        for played in game["rounds"]:
            expected = reference.play(played["guess"], played["actual"])
            rounds_checked += 1
            for field in ROUND_FIELDS:
                if getattr(expected, field) != played[field]:
                    mismatches += 1
                    print(f"MISMATCH {game['difficulty']} {played['question']} {field}: "
                          f"backend/game={getattr(expected, field)!r} mock={played[field]!r}")

        summary = game["summary"]
        reference_summary = (reference.total, reference.whisperer_count, reference.best_streak)
        mock_summary = (summary["total"], summary["whisperer_count"], summary["best_streak"])
        if reference_summary != mock_summary:
            mismatches += 1
            print(f"SUMMARY MISMATCH {game['difficulty']}: "
                  f"backend/game={reference_summary} mock={mock_summary}")

    print(f"{len(games)} games, {rounds_checked} rounds compared with backend/game: "
          f"{mismatches} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
