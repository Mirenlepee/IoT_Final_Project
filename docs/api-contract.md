# Game API contract

The HTTP contract between the web UI
([#28](https://github.com/Mirenlepee/IoT_Final_Project/issues/28),
[#33](https://github.com/Mirenlepee/IoT_Final_Project/issues/33)) and the game
endpoints of the REST API
([#27](https://github.com/Mirenlepee/IoT_Final_Project/issues/27)). It lets both
sides be built in parallel: the API implements it, and the UI ships with a mock
of it (`frontend/js/mock/`) so a round can be played before the API exists.

It follows the merged design documents, which win over the older issue texts:
[game design](game-design.md) (#4), the game flow in
[architecture](architecture.md#b-game-ui--api--sqlite--ui) (#13) and the pure
[`backend/game`](../backend/README.md#game-logic) module (#23). Change it only
through a pull request that **updates the API and the UI mock together** and is
reviewed by the author of each side.

## What changed compared with the text of #27

The first draft of #27 predates the design documents. These are the differences
and why:

| #27 as written | This contract | Why |
|----------------|---------------|-----|
| `POST /api/players` | Folded into `POST /api/sessions` | Players are a nickname only, with no password (game design, *Players*), so a separate resource has nothing to hold. The nickname is created or reused when the session starts |
| `POST /api/rounds` picks the question and stores a sensor snapshot | `POST /api/sessions` draws the whole question order | The unit of play is the **session** (game design, *Vocabulary*), and `GameSession` already draws and keeps the order |
| Snapshot of the sensors stored when the round is created | The real value is read **when the guess is submitted** | Game design, *The real value*: the player may move, and for "Distance (you)" they must be in place first. Architecture flow (b) asks the daemon over MQTT at that moment |
| `POST /api/rounds/{id}/guess` | `POST /api/sessions/{id}/guesses` | Same, with sessions as the resource |
| `GET /api/leaderboard?spot=` | `GET /api/leaderboard?scope=&period=&nickname=` | The game design defines four views (all/spot × all-time/today) and the player's own position |

What stays: **the real value is not present in any response before the guess is
submitted** (the definition of done of #27).

## Conventions

- Base path `/api`, JSON in both directions (`Content-Type: application/json`),
  UTF-8. The UI is served by the same FastAPI app, so it calls relative URLs and
  needs no CORS in production. During development the UI runs on another port,
  which is what the CORS setting of #25 is for.
- Timestamps are UTC ISO 8601 with `Z`, like the rest of the project.
- Ids are **opaque strings**: the UI never builds or parses them.
- Units are fixed by the question and returned as text (`"°C"`, `"% RH"`,
  `"lux"`, `"cm"`).
- Adding an optional field to a response is not a breaking change: the UI
  ignores fields it does not know. Removing or renaming one is.

### Errors

Every error has the same shape (this is the "consistent JSON error format" of
#25, including FastAPI's own `422`):

```json
{
  "error": {
    "code": "invalid_guess",
    "message": "temperature: the guess must be a multiple of 0.5",
    "details": { "min": -20, "max": 50, "step": 0.5 }
  }
}
```

`code` is a stable identifier that the UI switches on. `message` is English text
for logs and developers, and the UI shows its own wording. `details` is optional.

| Status | `code` | When | `details` |
|--------|--------|------|-----------|
| 422 | `validation_error` | Malformed body or a field that breaks its rules (nickname, difficulty) | `{"field": "nickname"}` |
| 422 | `invalid_guess` | Value out of range or off the step (`InvalidGuessError`). The round is **not** consumed: the player is asked again | `{"min", "max", "step"}` |
| 404 | `session_not_found` | Unknown session id | — |
| 409 | `session_finished` | A guess for a session that has no questions left | — |
| 409 | `question_mismatch` | `question` is not the current question (a double tap, or a stale screen) | `{"current": "humidity"}` |
| 410 | `session_expired` | The session passed its 15 minutes and is abandoned (game design, *Round flow*) | — |
| 500 | `internal_error` | Anything unexpected | — |

A **void round is not an error**: it is a normal `200` with `"void": true`.

## Objects

### Question

What the UI needs to ask one question. Ranges and steps come from
`GameConfig.input_ranges` and are **owned by the API**, because the light range
will be narrowed after the sensor calibration (#7, game design) and the UI must
never carry a stale copy.

```json
{ "id": "temperature", "quantity": "temperature", "unit": "°C", "min": -20, "max": 50, "step": 0.5 }
```

| Field | Type | Meaning |
|-------|------|---------|
| `id` | `light`, `temperature`, `humidity`, `distance_object`, `distance_you` | `Question` of `backend/game` |
| `quantity` | `light`, `temperature`, `humidity`, `distance` | `Question.quantity` |
| `unit`, `min`, `max`, `step` | text, number, number, number | Valid input of the guess |

The **wording** of each question and the **hint texts** (Easy level) belong to
the UI, keyed by `id` and `quantity`, so the API stays free of copy and the UI
can be translated. The API only says whether hints are on (`Session.hints`).

### RoundResult

Exactly the `RoundResult` of `backend/game`, plus the unit:

```json
{
  "question": "humidity", "guess": 64, "actual": 65, "unit": "% RH",
  "void": false, "base_score": 90, "hit": true, "whisperer": true,
  "streak": 2, "multiplier": 1.0, "bonus": 20, "points": 110
}
```

For a void round `actual` is `null`, `base_score`, `bonus` and `points` are `0`,
`hit` and `whisperer` are `false`, and `streak` keeps its value.

### Session

The state of a session after any call, so one object serves the start, the
resume after a page reload, and every step of the round.

```json
{
  "id": "5f0c1e0a",
  "nickname": "Ane",
  "difficulty": "normal",
  "spot": { "id": "dona-casilda", "name": "Parque de Doña Casilda" },
  "status": "in_progress",
  "hints": false,
  "started_at": "2026-12-01T10:02:11Z",
  "expires_at": "2026-12-01T10:17:11Z",
  "round": 1,
  "rounds_total": 4,
  "total": 0,
  "streak": 0,
  "question": { "id": "temperature", "quantity": "temperature", "unit": "°C", "min": -20, "max": 50, "step": 0.5 },
  "summary": null
}
```

| Field | Meaning |
|-------|---------|
| `nickname` | As stored: the first spelling used. Nicknames are case-insensitive, so `ane` and `Ane` are the same player |
| `status` | `in_progress` or `finished` |
| `hints` | `LevelRules.hints` |
| `expires_at` | `started_at` + 15 minutes |
| `round`, `rounds_total` | Position of `question` (1-based) and number of questions of the level |
| `total`, `streak` | `GameSession.total` and `.streak` after the rounds played |
| `question` | The question to ask now, or `null` when `status` is `finished`. **Never contains the real value** |
| `summary` | `null` until `status` is `finished`, then the object below |

When finished, `question` is `null` and:

```json
"summary": {
  "total": 240,
  "whisperer_count": 1,
  "best_streak": 3,
  "rounds": [ /* one RoundResult per question, in the order played */ ]
}
```

## Endpoints

### `POST /api/sessions` — start a session

Creates the player if the nickname is new, picks the station's current spot,
draws the question order (`GameSession(difficulty)`) and stores the session.

```http
POST /api/sessions
{ "nickname": "Ane", "difficulty": "normal" }
```

- `nickname`: 3–16 characters, letters, digits, `_` and `-`, case-insensitive.
- `difficulty`: `easy`, `normal` or `hard`.

Response `201` with the **Session** above (`round` 1, `total` 0, first question).
Errors: `422 validation_error`.

### `GET /api/sessions/{id}` — current state

Returns the **Session**. The UI calls it when the page is reloaded in the middle
of a game, so the player continues where they were. Errors: `404 session_not_found`,
`410 session_expired`.

### `POST /api/sessions/{id}/guesses` — submit a guess

```http
POST /api/sessions/5f0c1e0a/guesses
{ "question": "humidity", "value": 64 }
```

`question` must be the current question; it makes a double tap harmless (the
second request gets `409` instead of scoring the next question by accident).

What the API does, in order (architecture, flow b):

1. Check the session exists, is not expired or finished, and `question` matches.
2. Validate `value` (`validate_guess`) → `422 invalid_guess`, nothing consumed.
3. Ask the daemon for a fresh reading over MQTT (`cmd/measure`). If it does not
   answer in 3 s, or the value for that quantity is not `ok`, the round is void.
4. `GameSession.play(guess, actual)`, store the round, publish the feedback.

Response `200`:

```json
{
  "result": {
    "question": "humidity", "guess": 64, "actual": 65, "unit": "% RH",
    "void": false, "base_score": 90, "hit": true, "whisperer": true,
    "streak": 2, "multiplier": 1.0, "bonus": 20, "points": 110
  },
  "session": { /* Session after the round: next question, or finished + summary */ }
}
```

`GameSession` has no "restore" method, but it can be rebuilt from the database by
creating it with `order=` and replaying the stored rounds through `play()`.

### `GET /api/leaderboard` — rankings

Query parameters, all optional:

| Parameter | Values | Default | Meaning |
|-----------|--------|---------|---------|
| `scope` | `all`, `spot` | `all` | `spot` is the station's current spot |
| `period` | `all_time`, `today` | `all_time` | `today` is the calendar day in Europe/Madrid |
| `nickname` | a nickname | — | Adds the player's own entry in `me` |

Only finished sessions count, each player appears once (their best session), in
the order of the game design (total, Whisperer rounds, earlier finish). Response `200`:

```json
{
  "scope": "all",
  "period": "all_time",
  "spot": null,
  "entries": [
    { "position": 1, "nickname": "Ane", "total": 510, "whisperer_count": 2,
      "best_streak": 5, "difficulty": "hard", "finished_at": "2026-12-01T10:09:40Z" }
  ],
  "me": null
}
```

`entries` has at most 10 items. `me` has the same shape as an entry, with the
player's real `position`, so the UI can show it below the top 10. It is `null` if
no `nickname` was sent or the player has no finished session in that view.
`spot` is the spot object when `scope` is `spot`, otherwise `null`.

### `GET /api/players/{nickname}/history` — a player's games

Added by #33. `nickname` follows the same rule as in `POST /api/sessions`, in any
capitalisation. Response `200`:

```json
{
  "nickname": "Ane",
  "games_finished": 1,
  "best_total": 510,
  "best_streak": 5,
  "whisperer_count": 2,
  "sessions": [
    { "status": "finished", "difficulty": "hard",
      "spot": { "id": "dona-casilda", "name": "Parque de Doña Casilda" },
      "started_at": "2026-12-01T10:02:11Z", "finished_at": "2026-12-01T10:09:40Z",
      "total": 510, "whisperer_count": 2, "best_streak": 5 }
  ]
}
```

| Field | Meaning |
|-------|---------|
| `nickname` | As stored (the first spelling used); as requested if it never played |
| `games_finished`, `best_total`, `best_streak`, `whisperer_count` | Over **all** the finished sessions. `whisperer_count` adds up the Nature Whisperer rounds: above 0, the player has the badge |
| `sessions` | The latest 20 sessions of any status, newest first |
| `status` | `finished`, `in_progress` or `abandoned` (passed its 15 minutes) |
| `finished_at`, `total`, `whisperer_count`, `best_streak` of a session | `null` unless `status` is `finished` |

A nickname that never played is not an error: the counts are `0` and `sessions`
is empty. Errors: `422 validation_error`.

A session in the history carries **no id**: with the id of a game in progress,
anybody who knows the nickname could answer its questions.

The *current* streak is not part of the history: streaks start at 0 in every
session (game design, *Streaks*), so it is `Session.streak` of the game in
progress.

### `GET /api/conditions` — verdict for a walk (#21, #26)

Belongs to #26. The reveal screen shows the verdict, so the UI depends on only
two fields and ignores the rest (for example `reasons`, until #21 defines them):

```json
{ "level": "good", "ts": "2026-12-01T10:03:02Z" }
```

`level` is `good`, `fair`, `poor` or `unknown`. `unknown` means the station has
no recent reading to judge ([conditions.md](conditions.md)); `ts` is then `null`
if there is no reading at all. The UI calls this endpoint **after** the guess is
scored and treats a failure as non-fatal: the reveal is shown without the
verdict.

### `GET /api/spots` — play spots for the map (#34)

Every spot with its position, the walk conditions measured there and the best
score ever played there. The map screen shows them as markers, and as a list
under the map for anyone who cannot use the map (no internet for the tiles, a
screen reader).

```json
{
  "readings_available": true,
  "spots": [
    {
      "id": "dona-casilda",
      "name": "Parque de Doña Casilda de Iturrizar",
      "lat": 43.2657937,
      "lon": -2.941587,
      "current": true,
      "conditions": { "level": "good", "ts": "2026-12-01T10:03:02.000Z", "simulated": false },
      "best_score": { "nickname": "Miren", "total": 498, "difficulty": "normal" }
    },
    {
      "id": "europa",
      "name": "Parque Europa",
      "lat": 43.2538482,
      "lon": -2.9047895,
      "current": false,
      "conditions": { "level": "unknown", "ts": null, "simulated": false },
      "best_score": null
    }
  ]
}
```

- `current` is the spot where the station is installed now (`SPOT_ID`).
- `conditions` is the same verdict as `/api/conditions` (`good`, `fair`, `poor`,
  `unknown`), computed from the readings **tagged with that spot**. Values older
  than five minutes are ignored, so a spot nobody is measuring is `unknown`, and
  `ts` is then the time of its last reading (`null` if it never had one).
  `simulated` is true when the verdict rests on simulated sensor values; the UI
  says so.
- `best_score` is the best finished game played at the spot, or `null`.
- `readings_available` is `false` when InfluxDB could not be queried. The spots
  and the scores still come back, with every verdict `unknown`.

### `GET /api/external` — official forecast and air quality (#37)

What third-party services say about a spot, to show next to what the station measures.
Query: `spot` (a spot id, default the station's spot). It **always answers 200** (404 only
for an unknown spot): a service that is down, slow, or has nothing recent gives `null`, and
the UI hides that block. The game never needs this endpoint.

```json
{
  "spot": { "id": "dona-casilda", "name": "Parque de Doña Casilda de Iturrizar" },
  "forecast": {
    "source": "Open-Meteo", "attribution": "Weather data by Open-Meteo.com",
    "ts": "2026-12-10T11:30:00.000Z", "stale": false,
    "temperature": 13.4, "humidity": 70.0, "uv_index": 1.25, "uv_level": "low"
  },
  "air_quality": {
    "source": "Open Data Euskadi", "attribution": "Air quality: Open Data Euskadi",
    "ts": "2026-12-10T06:00:00.000Z", "stale": false, "index": "Muy buena", "level": "good",
    "station": { "id": "60", "name": "Mazarredo", "distance_km": 0.56 }
  },
  "comparison": {
    "temperature": { "station": 14.1, "forecast": 13.4, "difference": 0.7, "unit": "°C" },
    "humidity": { "station": 68.0, "forecast": 70.0, "difference": -2.0, "unit": "%" }
  }
}
```

- `forecast` is a **model**, not a measurement; `ts` is the time of its values (UTC).
  `uv_level` is the WHO scale: `low`, `moderate`, `high`, `very_high`, `extreme`.
- `air_quality.index` is the official label in Spanish, and `level` says it as the walk
  scale (`good`, `fair`, `poor`, or `unknown` for a label never seen). Its `ts` is the
  hour of the reading, which arrives hours late.
- `stale: true` means the service could not be asked again and the value is an older one.
- `comparison` is only for the station's own spot, and only when the forecast is not
  stale and the station has fresh readings that are not simulated; it can hold only one
  of the two quantities. It never makes the endpoint fail when InfluxDB is down: it is
  `null`.
- The verdict of `/api/conditions` does **not** use these data
  ([why](external-data.md#in-the-product-37)).

## Cheating and its limits

The game endpoints never expose the answer before the guess, but
`GET /api/readings/latest` (#26) is public and returns the current values, and so
does Grafana on the LAN. A player who wants to cheat can look there. This is
accepted for the MVP: there are no accounts or prizes, and the leaderboard is a
friendly one. If it becomes a problem, the readings endpoints could be limited to
the station keeper.

For the same reason (no accounts), anybody can ask for the history of any
nickname. It holds scores, spots and times of play, and no personal data.

## Resolved points

| Question | Answer |
|----------|--------|
| Confirm this contract, and that the error shape above is the one of #25 | Implemented as written in #27 (`backend/app/routers/game.py`). #25 uses this error shape. It adds two optional fields the UI can ignore: `request_id` (also in the `X-Request-ID` header and the log) and, for `validation_error`, `details.errors` with every invalid field |
| Shape of `reasons` in `/api/conditions` | Defined by #21 in [conditions.md](conditions.md): `{factor, level, code, message, value}`, poor reasons first, with a stable `code` for translations |
| Does the leaderboard `today` view need the Europe/Madrid conversion on the API side or in SQL? | API side: `storage.day_bounds()` converts the Madrid calendar day to a UTC range, and SQL compares the stored UTC timestamps (#24) |

Session ids are 8 random hex characters (`5f0c1e0a`), not the database key, so a
session cannot be guessed and answered by someone else.
