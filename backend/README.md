# backend/

REST API (with OpenAPI documentation), game logic (questions, scoring, streaks)
and the SQLite data-access layer for players, spots, rounds and scores.

| Folder | Contents | Issue |
|--------|----------|-------|
| [`app/`](app/) | FastAPI application: config, error format, logging, routers | #25 |
| [`game/`](game/) | Pure game logic | #23 |
| `conditions/` | Walk conditions verdict (good / fair / poor). *Arrives with the #21 branch* | #21 |
| [`storage/`](storage/) | SQLite schema, migrations, repository, backups | #24 |
| [`scripts/`](scripts/) | One-off scripts (external data spike) | #30 |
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
`CORS_ORIGINS` (JSON list), `GAME_DB_PATH`, `INFLUXDB_URL`, `MQTT_HOST`,
`MQTT_PORT` (shared with the station daemon), `FRONTEND_DIR`.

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
| 503 | — | `/health` when the game database is down |

### Pending dependencies

Search the code for `DEPENDENCY(#` to find each hook point.

| Issue | What is missing | Hook point |
|-------|-----------------|------------|
| **#26** Readings API | Latest, history and conditions endpoints | New `app/routers/readings.py`, registered in `app/main.py` → `create_app` under `/api` |
| **#27** Game API | Players, sessions, guesses, leaderboard endpoints | New `app/routers/game.py` (use `app.state.repo`), registered the same way |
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
