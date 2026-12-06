# backend/

REST API (with OpenAPI documentation), game logic (questions, scoring, streaks)
and the SQLite data-access layer for players, spots, rounds and scores.

| Folder | Contents | Issue |
|--------|----------|-------|
| [`app/`](app/) | FastAPI application: config, error format, logging, routers | #25 |
| [`game/`](game/) | Pure game logic | #23 |
| [`conditions/`](conditions/) | Walk conditions verdict (good / fair / poor) | #21 |
| [`storage/`](storage/) | SQLite schema, migrations, repository, backups | #24 |
| [`scripts/`](scripts/) | `smoke_test.py` (checks a running system end to end, [QA](../docs/qa.md)), `seed_simulated_readings.py`, external data spike | #47, #26, #30 |
| [`tests/`](tests/) | pytest suite | — |

## Run the API

From `backend/`, with the virtual environment of [Tests](#tests) active:

```bash
# Optional: copy ../.env.example to ../.env and adjust it. For a laptop, at least:
#   GAME_DB_PATH=data/game.db
python -m storage.init_db                      # create the database and load the spots
uvicorn app.main:app --reload --no-access-log  # http://127.0.0.1:8000
```

- **Interactive docs:** <http://127.0.0.1:8000/docs> (Swagger UI). Raw
  OpenAPI: `/openapi.json`. Export it to a file without starting a server:
  `python -m app.export_openapi openapi.json`.
- **Web UI (#28):** <http://127.0.0.1:8000/>, served by the API itself from
  `frontend/` (set `FRONTEND_DIR=` empty to disable it).
- **Health:** <http://127.0.0.1:8000/health>. `ok`, or `degraded` when
  InfluxDB or the MQTT broker is not running (start them with
  `docker compose -f deploy/docker-compose.yml up -d` from the repository root),
  or `down` with HTTP 503 if the game database fails.
- `--no-access-log` because the API already logs every request, with its
  request id: `GET /health -> 200 (3.1 ms) [5eff73a459af]`.

**On the Raspberry Pi**, in the station venv, listening on the network so
phones can reach it:

```bash
cd ~/IoT_Final_Project/backend
/opt/nature-guess/venv/bin/pip install -r requirements.txt
/opt/nature-guess/venv/bin/python -m storage.init_db
/opt/nature-guess/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
```

Then open `http://<pi-address>:8000/` from a phone (the game) or
`http://<pi-address>:8000/docs` from a laptop on the same network.

### Configuration

Read from environment variables and the repository's `.env` (documented in
[`.env.example`](../.env.example)): `API_HOST`, `API_PORT`, `LOG_LEVEL`,
`CORS_ORIGINS` (JSON list), `GAME_DB_PATH`, `INFLUXDB_URL`, `INFLUXDB_TOKEN`, `INFLUXDB_ORG`,
`INFLUXDB_BUCKET`, `MQTT_HOST`, `MQTT_PORT` (shared with the station daemon), `FRONTEND_DIR`,
`MQTT_USERNAME`, `MQTT_PASSWORD`, `STATION_ID`, `SPOT_ID`, `GAME_MAX_READING_AGE_S`,
`READINGS_LATEST_WINDOW_H`, `READINGS_STALE_AFTER_S`.

### Readings endpoints (#26)

Telemetry from InfluxDB. All times are UTC ISO 8601; every value has its unit.
Examples of each response are in `/docs`.

| Endpoint | Returns |
|----------|---------|
| `GET /api/readings/latest` | Newest value of each sensor in the last 24 h, with unit, time and `stale` (older than 5 min). 404 if the station sent nothing |
| `GET /api/readings?from=&to=&sensor=&every=&limit=` | History in `[from, to)`, oldest first. Defaults: last 24 h, all sensors, raw points. `sensor` can be repeated; `every` (`1m` … `1d`) averages per window; at most 31 days and 1000 points per page, with `next` pointing to the following page |
| `GET /api/conditions` | Walk verdict (docs/conditions.md) from the latest fresh values, with reasons and the readings used |
| `GET /api/reports/daily?spot=&day=` | UTC-day sensor statistics and game misjudgement ranking for one spot. `day` defaults to today in UTC |

The readings endpoints take an optional `station` (default `STATION_ID`) and answer 503
`readings_unavailable` when InfluxDB is down; the game endpoints keep working.
The daily report summarizes each sensor's count, mean, median, minimum, maximum
and hourly trend. Its game ranking uses mean lost base-score points per
quantity, considering only non-void rounds from finished sessions at that spot
on the selected day. The report also answers 503 if InfluxDB is unavailable.

**With simulated data, in development** — the whole real pipeline (daemon #17
→ Mosquitto → Telegraf #18 → InfluxDB) with simulated sensors, from the
repository root:

```bash
docker compose -f deploy/docker-compose.yml up -d                     # Mosquitto, Telegraf, InfluxDB, Grafana
pip install -r station/requirements-dev.txt                           # or just: pip install paho-mqtt
python -m station.daemon.mqtt_daemon --mode simulated                 # a reading every 10 s
```

To fill InfluxDB with a day of history at once (for the charts), without the
daemon: `python backend/scripts/seed_simulated_readings.py` (`--live` keeps writing).

> **Windows:** if `docker compose up` fails with *"ports are not available …
> 8086"*, Hyper-V has reserved that port (`netsh int ipv4 show
> excludedportrange protocol=tcp`). Publish InfluxDB on another port with a
> local override file (`ports: !override ["18086:8086"]`) and set
> `INFLUXDB_URL=http://localhost:18086`.

The integration tests against a real InfluxDB run only when
`NG_TEST_INFLUXDB_URL` is set:
`NG_TEST_INFLUXDB_URL=http://localhost:8086 pytest tests/test_readings_influx.py`.

### Game endpoints (#27)

Exactly [`docs/api-contract.md`](../docs/api-contract.md), the contract the web
UI (#28) and its mock are built on:

| Endpoint | Does |
|----------|------|
| `POST /api/sessions` `{"nickname", "difficulty"}` | Starts a session at the station's spot (`SPOT_ID`): Session with the first question |
| `GET /api/sessions/{id}` | The Session, to resume after a reload. `404 session_not_found`, `410 session_expired` |
| `POST /api/sessions/{id}/guesses` `{"question", "value"}` | Measures the real value **now**, scores the guess and returns `{result, session}`. `409 question_mismatch` (double tap) / `session_finished`, `422 invalid_guess` (nothing consumed) |
| `GET /api/leaderboard?scope=all\|spot&period=all_time\|today&nickname=` | Top 10 (best session per player) and the player's own row in `me` |
| `GET /api/players/{nickname}/history` | The player's latest 20 sessions and the totals over all the finished ones (#33). No session ids |
| `GET /api/spots` | Every play spot with its position, the walk conditions measured there, the best score and which one the station is at (#34). Still answers if InfluxDB is down |

The conditions of `/api/spots` come from the readings tagged with each spot
(`location` in InfluxDB), so only a spot where a station is, or recently was, has
a verdict; the others are `unknown`. To see two spots with live data on a laptop,
write simulated readings for a second one next to the daemon's:
`python backend/scripts/seed_simulated_readings.py --spot europa --hours 1 --live`.
Their verdict is marked `simulated`, and the map says so.

**The real value is never in a response before the guess**: it is measured
when the guess arrives. The API asks the station daemon over MQTT
(`cmd/measure` → `reply/measure`, 3 s; no answer or a sensor not `ok` = void
round) and publishes the result to `cmd/feedback`. Only when the broker is not
reachable (a laptop without Docker) it uses the newest InfluxDB reading if it
is at most `GAME_MAX_READING_AGE_S` (60 s) old.

A whole session with curl, with the stack and the daemon running (see
*Readings endpoints* above) and `python -m storage.init_db` done:

```bash
API=http://127.0.0.1:8000; J='Content-Type: application/json'
curl -X POST $API/api/sessions -H "$J" -d '{"nickname":"ane","difficulty":"normal"}'   # -> id, question
curl -X POST $API/api/sessions/<id>/guesses -H "$J" -d '{"question":"temperature","value":18}'
# ...one guess per question (the response says the next one) until "status": "finished"
curl "$API/api/leaderboard?scope=spot&period=today&nickname=ane"
curl "$API/api/players/ane/history"
```

### Errors

Every error has the shape of [`docs/api-contract.md`](../docs/api-contract.md):
`code` is stable for the UI, `message` is for developers, `details` is an
optional object. `request_id` is an extra field, also in the `X-Request-ID`
header and in the server log line of the request.

```json
{"error": {"code": "invalid_guess", "message": "temperature: the guess must be a multiple of 0.5",
           "details": {"min": -20, "max": 50, "step": 0.5}, "request_id": "1d5993086988"}}
```

| HTTP | `code` | When |
|------|--------|------|
| 404 | `not_found` | Unknown route, or a player/spot/session that does not exist |
| 405 | `method_not_allowed` | Wrong HTTP method |
| 409 | `conflict` | The action does not fit the state (e.g. a round in a finished session) |
| 422 | `validation_error` | Invalid request body or parameters; `details.field` is the first invalid field, `details.errors` lists all |
| 422 | `invalid_guess` | Guess out of range or not on the step (game design) |
| 500 | `internal_error` | Unexpected error; the traceback is only in the log |
| 503 | `readings_unavailable` | InfluxDB is down (readings endpoints only) |
| 503 | — | `/health` when the game database is down |

### Pending dependencies

Search the code for `DEPENDENCY(#` to find each hook point.

| Issue | What is missing | Hook point |
|-------|-----------------|------------|
| **#35** Game feedback on the station | The API publishes `.../cmd/feedback` after every guess, but the daemon does not subscribe to it yet | `station/daemon/mqtt_daemon.py`: subscribe to `cmd/feedback` and drive the LED/buzzer (`app/mqtt_link.py` → `publish_feedback`) |
| **#37** External data | `/api/conditions` does not use air quality or UV yet | `app/routers/readings.py` → `conditions()` |
| **#40** systemd | Starting the API at boot on the Pi | A unit running the uvicorn command above |
| **#43** API docs | Committed copy of the OpenAPI document, kept up to date in CI | `app/export_openapi.py` |

## Game logic

[`game/`](game/) holds the game rules from
[`docs/game-design.md`](../docs/game-design.md): scoring, Nature Whisperer bonus,
streaks and difficulty levels. It is pure Python with no I/O, so the API and the
station can both use it and it can be tested without hardware.

```python
from game import Difficulty, GameSession

session = GameSession(Difficulty.NORMAL)
question = session.current_question          # e.g. Question.TEMPERATURE
result = session.play(guess=19.0, actual=18.0)
result.points, session.total, session.streak
```

## Tests

From `backend/`:

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows; on Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```
