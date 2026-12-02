# Sprint Review 2 — 3 December 2026

**5 minutes per group, no slides:** show the working system, the repository and
the project board. Checkpoint: partial functionality working, with at least one
complete flow from sensor to storage and visualisation, **shown live**.

Issue: [#32](https://github.com/Mirenlepee/IoT_Final_Project/issues/32).

## Before the review

Start everything **at least 15 minutes before**, so that Grafana already has a
curve to show. These commands run the whole system on one laptop with
**simulated sensors**, from the repository root.

```bash
# Once
git switch main && git pull                # with the pull requests merged by then
python3 -m venv .venv                      # Python 3.11 or newer
source .venv/bin/activate
pip install -r backend/requirements.txt

# Terminal 1: Mosquitto, Telegraf, InfluxDB, Grafana (Docker running)
docker compose -f deploy/docker-compose.yml up -d

# Terminal 2: the station
source .venv/bin/activate
STATION_SAMPLE_INTERVAL_S=5 python -m station.daemon.mqtt_daemon --mode simulated

# Terminal 3: API and web UI
source .venv/bin/activate
cd backend
export GAME_DB_PATH=data/demo.db           # delete the file to empty the leaderboard
python -m storage.init_db
uvicorn app.main:app --no-access-log

# Terminal 4: the messages the station publishes
docker exec nature-guess-mosquitto mosquitto_sub -t 'nature-guess/v1/+/telemetry' -v
```

On the Raspberry Pi with the real sensors the daemon runs with
`--mode hardware` ([station](../station/README.md)) and the API with
`--host 0.0.0.0` ([backend](../backend/README.md#run-the-api)). That variant
needs its own rehearsal.

Open these tabs, in this order:

1. [Project board](https://github.com/users/Mirenlepee/projects/2), view *Sprint backlog*
2. Grafana: <http://localhost:3000/d/nature-guess?from=now-15m&to=now&refresh=10s> (log in first, see the [README](../README.md#data-visualization))
3. Web UI: <http://127.0.0.1:8000/>
4. API documentation: <http://127.0.0.1:8000/docs>
5. [Pull requests](https://github.com/Mirenlepee/IoT_Final_Project/pulls?q=is%3Apr) and [Actions](https://github.com/Mirenlepee/IoT_Final_Project/actions)

Check: <http://127.0.0.1:8000/health> says `ok`, and one test round shows real
values (not "No reading this time").

## Demo script (5:00)

| Time | Show | Say |
|------|------|-----|
| 0:00–0:30 | Board | Nature Guess: you guess what the station measures in a park, then see the real value. Sprint 2 goal: one complete flow, end to end |
| 0:30–1:00 | Terminal 2 and terminal 4 | The daemon samples light, temperature, humidity and distance and publishes JSON over MQTT. Say clearly if the sensors are simulated |
| 1:00–2:00 | Grafana | Telegraf writes each message to InfluxDB; the dashboard refreshes every 10 s. Point at the newest point arriving |
| 2:00–3:30 | Web UI, **Easy** level (3 questions) | The guess goes to the API, which asks the station for a fresh measurement over MQTT, scores it and shows the walk verdict. Finish on the leaderboard position |
| 3:30–4:15 | `/docs`, Actions, a pull request | REST API documented with OpenAPI; lint and tests run on every pull request |
| 4:15–5:00 | Board, Sprint 3 milestone | What is left for the MVP and what is cut |

Rehearse it twice with a timer. If time runs short, play only the first question
and skip `/docs`.

## If something fails

| Symptom | Reason and way out |
|---------|--------------------|
| "No reading this time" on every round | The daemon is not running, or it takes more than 3 s to measure (possible with real sensors, not measured yet). Restart it; as a last resort use `--mode simulated` and say so |
| `/health` says `degraded` | The answer names the dependency that is down |
| Grafana shows no CPU temperature or memory | Expected on a laptop; the Pi reports them |
| Distance reads "lengthcm" in Grafana | Known mistake in the unit of the dashboard |
| The phone cannot open the game | Play in the laptop browser with the phone view of the developer tools |

## Sprint 2 status (2 December)

| Area | Issues | State |
|------|--------|-------|
| Station and MQTT | #16, #17, #22, #31 | Closed |
| Storage and visualisation | #18, #19, #20 | Closed |
| API, database, game logic, conditions | #21, #23–#27, #30 | Closed |
| CI | #29 | Closed |
| Web UI | #28 | **Open**: [#79](https://github.com/Mirenlepee/IoT_Final_Project/pull/79) in review; a round from a real phone is still to be done |
| This review | #32 | Open |

Checked on 2 December on a laptop with simulated sensors: station → MQTT →
InfluxDB → Grafana, and whole games at the three levels from the web UI against
the API. The same check on the Pi with the real sensors is not part of this.

## Retrospective (draft, to agree as a team)

**Went well**

- Writing the [API contract](api-contract.md) first let the UI be built before
  the API existed. When they met, one difference showed up (the `unknown` walk
  verdict).
- The simulated mode makes the whole chain runnable on any laptop.
- CI runs lint and tests on every pull request.

**Did not go well**

- The backend was merged on 1 December, so the UI could only be integrated at
  the very end of the sprint.
- Pull requests are being merged without a recorded review, against
  [CONTRIBUTING](../CONTRIBUTING.md).
- The text of #27 no longer matched the design documents and stayed that way.
- Unit tests did not cover simultaneous players: playing with 12 at once on
  2 December broke games. A fix is prepared.

**Actions for Sprint 3**

- Small pull requests, merged as they are ready, not all at the end.
- One teammate approves before merging.
- Every change to the game is tried end to end before closing its issue.

## Sprint 3 plan (proposal, to agree as a team)

Delivery is on **11 December**. The
[backlog](product-backlog.md#moscow-and-the-mvp-cut-line) already says what goes
first: the *Could* items.

**Cut:** #38 (notifications) and #39 (edge AI).
**Only if the Musts are on track:** #34 (map), #37 (external data), #42
(accessibility), #45 (code quality, better done inside each pull request).

**Balance the work.** Open Sprint 3 issues: sararegalado 10, Mirenlepee 3,
lucasEcheverria 2, luca-mix 1, nobody 2. Suggested changes:

- #35 (game → actuators, nobody): lucasEcheverria, who wrote the actuator rules.
- #46 (public repository): Mirenlepee, because changing visibility needs the owner.
- #45: each person for their own code.
- #47 and #50: everyone.

| When | Work |
|------|------|
| 3–4 Dec | Merge the open pull requests; phone round (closes #28); #35, #40 (start at boot), #33 (leaderboard and history) |
| 5–7 Dec | #36 (analytics), #43 (OpenAPI); then the *Should* items |
| 7–8 Dec | #41 field test, which needs #40 and #28 |
| 9 Dec | Fix what the field test finds; #47 bug bash; #44 README and wiki; #46 |
| 10 Dec | #48 release `v1.0`; #49 ALUD submission |
| 11 Dec | Margin only |

**Not in any issue yet:**

- Measure how long the daemon takes to answer with the real sensors (the game
  waits 3 s).
- Grafana distance unit.
- The [backlog](product-backlog.md) still lists #11 (LCD and buttons), which was
  deleted.
- Run the mock parity check (`frontend/tests/check_mock_parity.py`) in CI.
- The assignment names digital, analogue **and I2C** sensors. Today the I2C bus
  only carries the Base HAT converter, and the LCD is optional: ask the
  instructor whether that is enough.
