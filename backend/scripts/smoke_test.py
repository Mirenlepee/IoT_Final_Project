"""Check a running system from the outside, end to end (#47).

It only talks HTTP to the API, like a phone does, so it covers the whole chain:
station -> MQTT -> Telegraf -> InfluxDB -> API, and a complete game that makes
the API ask the station for a fresh measurement.

    # Anywhere, with the stack, the station and the API running (README, Quickstart)
    python backend/scripts/smoke_test.py
    python backend/scripts/smoke_test.py --url http://pi.local:8000 --expect-real

Standard library only, so it runs on the Pi without installing anything.
Exit code 0 when every check passes, 1 otherwise.

It plays one game as the player ``smoke-test`` and leaves it in the database.
Run it BEFORE the demo and delete the demo database afterwards (README, "Demo
on the Raspberry Pi"), or the leaderboard starts with a game nobody played.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable

NICKNAME = "smoke-test"
SENSORS = ("temperature", "humidity", "light", "distance")


class Api:
    def __init__(self, base: str, timeout: float = 20.0):
        self.base = base.rstrip("/")
        self.timeout = timeout

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base + path, method=method, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")


def valid_guess(question: dict) -> float:
    """A value inside the range and on the step of the question: the middle one."""
    step = question["step"]
    middle = (question["min"] + question["max"]) / 2
    return round(round(middle / step) * step, 6)


def run(api: Api, expect_real: bool) -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    state: dict = {}

    def check(name: str) -> Callable:
        """Register a check; an exception counts as a failure, and later checks still run."""
        def wrap(function: Callable[[], str]) -> Callable:
            try:
                results.append((name, True, function() or ""))
            except Exception as error:  # a smoke test reports, it does not stop
                results.append((name, False, f"{type(error).__name__}: {error}"))
            return function
        return wrap

    @check("health: database, InfluxDB, MQTT and station are ok")
    def _():
        status, body = api.call("GET", "/health")
        bad = {k: v["status"] for k, v in body.get("checks", {}).items() if v["status"] != "ok"}
        assert status == 200 and not bad, f"HTTP {status}, not ok: {bad or body}"

    @check("readings: the four sensors have a fresh value")
    def _():
        status, body = api.call("GET", "/api/readings/latest")
        assert status == 200, f"HTTP {status}"
        missing = [s for s in SENSORS if body["readings"].get(s, {}).get("value") is None
                   or body["readings"][s]["stale"]]
        assert not missing, f"no fresh value for: {', '.join(missing)}"
        state["simulated"] = body["simulated"]
        return "simulated values" if body["simulated"] else "real sensors"

    @check("readings: the real sensors are in use (--expect-real)")
    def _():
        if expect_real:
            assert state.get("simulated") is False, "the station is publishing simulated values"
        return "" if expect_real else "skipped"

    @check("readings: the history reaches InfluxDB")
    def _():
        status, body = api.call("GET", "/api/readings?sensor=temperature&limit=5")
        assert status == 200 and body["points"], "no points in the last 24 h"
        return f"{len(body['points'])} points"

    @check("conditions: the walk verdict is good, fair or poor")
    def _():
        status, body = api.call("GET", "/api/conditions")
        assert status == 200 and body["level"] in ("good", "fair", "poor"), body.get("level")
        return body["level"]

    @check("external: the official forecast and air quality answer (empty without internet is fine)")
    def _():
        status, body = api.call("GET", "/api/external")
        assert status == 200, f"HTTP {status}"
        assert {"spot", "forecast", "air_quality", "comparison"} <= set(body), "unexpected shape"
        shown = [name for name in ("forecast", "air_quality", "comparison") if body[name]]
        return ", ".join(shown) if shown else "no data (the Pi has no internet, or the services are slow)"

    @check("game: a whole session is played with a fresh measurement per round")
    def _():
        status, session = api.call("POST", "/api/sessions", {"nickname": NICKNAME, "difficulty": "normal"})
        assert status in (200, 201), f"cannot start: HTTP {status} {session}"
        state["session"] = session["id"]
        voids, slowest = 0, 0.0
        for _round in range(session["rounds_total"]):
            question = session["question"]
            started = time.monotonic()
            status, answer = api.call(
                "POST", f"/api/sessions/{session['id']}/guesses",
                {"question": question["id"], "value": valid_guess(question)},
            )
            slowest = max(slowest, time.monotonic() - started)
            assert status == 200, f"guess on {question['id']}: HTTP {status} {answer}"
            voids += answer["result"]["void"]
            session = answer["session"]
        assert session["status"] == "finished", f"status is {session['status']} after the last round"
        assert voids == 0, f"{voids} void round(s): the station did not answer in time"
        state["total"] = session["total"]
        return f"{session['rounds_total']} rounds, {session['total']} points, slowest round {slowest:.1f} s"

    @check("leaderboard: the finished game is on it")
    def _():
        status, body = api.call("GET", f"/api/leaderboard?nickname={NICKNAME}")
        assert status == 200 and body["me"] is not None, "the player is not on the leaderboard"
        return f"place {body['me']['position']}"

    @check("history: the finished game is in 'My games'")
    def _():
        status, body = api.call("GET", f"/api/players/{NICKNAME}/history")
        assert status == 200 and body["games_finished"] >= 1, body
        return f"{body['games_finished']} finished"

    @check("spots: the map has spots, and one has the station")
    def _():
        status, body = api.call("GET", "/api/spots")
        current = [s["id"] for s in body["spots"] if s["current"]]
        assert status == 200 and len(body["spots"]) >= 1 and len(current) == 1, f"current spots: {current}"
        assert body["readings_available"], "the API cannot read the conditions"
        state["spot"] = current[0]
        return f"{len(body['spots'])} spots, station at {current[0]}"

    @check("report: the daily report of the spot has readings")
    def _():
        status, body = api.call("GET", f"/api/reports/daily?spot={state['spot']}")
        assert status == 200 and body["readings"], "no readings in today's report"
        return f"{body['readings']['temperature']['count']} temperature readings"

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API address (default %(default)s)")
    parser.add_argument("--expect-real", action="store_true",
                        help="fail if the station publishes simulated values (use on the Pi)")
    args = parser.parse_args()

    try:
        results = run(Api(args.url), args.expect_real)
    except OSError as error:
        print(f"Cannot reach {args.url}: {error}", file=sys.stderr)
        return 1

    for name, ok, detail in results:
        print(f"[{'ok' if ok else 'FAIL':>4}] {name}" + (f" - {detail}" if detail else ""))
    failed = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - failed}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
