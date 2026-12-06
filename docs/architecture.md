# System architecture

Components of **Geo-Adventure "Nature Guess"**, where each one runs, how data
flows between them, the contracts they share (MQTT topics and the sensor
reading JSON) and the key technology decisions. Issue:
[#13](https://github.com/Mirenlepee/IoT_Final_Project/issues/13).

The contracts in [MQTT topics](#mqtt-topics) and
[Sensor reading](#sensor-reading-json) are what lets the station (#14, #17), the
ingestion (#18), the API (#25–#27) and the UI (#28) be built in parallel. Change
them only through a pull request reviewed by the whole team.

Related documents: [hardware](hardware.md) (#6), [Raspberry Pi setup](raspberry-pi-setup.md) (#5),
[game design](game-design.md) (#4), [game API contract](api-contract.md) (#27, #28),
[external data](external-data.md) (#30).

## Overview

```mermaid
flowchart LR
    subgraph PI["Raspberry Pi 5 (station-01)"]
        direction LR
        subgraph NATIVE["Native: Python venv + systemd"]
            DAEMON["Station daemon<br/>sensors + actuators<br/>(#14, #17, #22)"]
            API["REST API + game logic<br/>FastAPI (#23, #25–#27)<br/>serves the web UI"]
            SQLITE[("SQLite<br/>players, spots,<br/>sessions, rounds")]
            JOBS["Cron jobs<br/>analytics, alerts<br/>(#36, #38)"]
        end
        subgraph DOCKER["Docker Compose"]
            BROKER{{"Mosquitto<br/>MQTT broker (#16)"}}
            INGEST["Telegraf<br/>MQTT → InfluxDB (#18)"]
            INFLUX[("InfluxDB 2<br/>time series (#12)")]
            GRAFANA["Grafana<br/>dashboards (#19)"]
        end
        HW["Grove sensors, LED,<br/>buzzer, LCD (#6)"]
    end

    PHONE["Player's phone<br/>web UI (#28)"]
    KEEPER["Station keeper<br/>laptop or phone"]
    EXT["External APIs<br/>air quality, Open-Meteo (#37)"]
    NOTIFY["Telegram / ntfy (#38)"]

    HW <--> DAEMON
    DAEMON -- "telemetry, health,<br/>measure replies" --> BROKER
    BROKER -- "commands:<br/>measure, feedback" --> DAEMON
    BROKER --> INGEST --> INFLUX --> GRAFANA
    API <-->|"measure, feedback"| BROKER
    API <--> SQLITE
    API -- "latest, history" --> INFLUX
    API -- "HTTPS, cached" --> EXT
    JOBS --> INFLUX
    JOBS -- HTTPS --> NOTIFY
    PHONE -- "HTTP :8000" --> API
    KEEPER -- "HTTP :3000" --> GRAFANA
```

**Principles:**

- **Everything runs on the Pi.** The station must work in a park with no
  laptop and possibly no internet. The campus network also closes outbound MQTT
  ports, so a cloud broker is not an option: the broker is local.
- **The daemon is the only process that touches the hardware.** GPIO and the
  I2C ADC cannot be shared safely between processes, so the API never reads a
  sensor or drives an LED itself. It asks the daemon over MQTT.
- **MQTT is the backbone between processes.** The daemon does not know who
  consumes its readings. New consumers (ingestion, alerts, edge AI #39)
  subscribe without changing the daemon.
- **Two stores, each for what it is good at.** InfluxDB holds the time series
  (readings, Pi health), and SQLite holds the game's relational data (players,
  sessions, rounds).
- **External services are optional.** If the internet is down, the game, the
  telemetry and the dashboards keep working. Only the external-data blocks and
  notifications disappear.

## Components

| Component | Technology | Runs on | Started by | Issue |
|-----------|------------|---------|------------|-------|
| Station daemon | Python 3, `gpiozero`/`lgpio`, `smbus2`, `paho-mqtt` | Pi, native venv `/opt/nature-guess/venv` | systemd | #14, #17, #22, #35 |
| MQTT broker | Eclipse Mosquitto 2 | Pi, Docker | Compose (`restart: unless-stopped`) | #16 |
| Ingestion | Telegraf (`mqtt_consumer` → `influxdb_v2`) | Pi, Docker | Compose | #18 |
| Time-series store | InfluxDB 2.7, bucket `sensor-data` | Pi, Docker | Compose | #12 |
| Dashboards | Grafana 11 | Pi, Docker | Compose | #12, #19, #20 |
| REST API + game logic | FastAPI + Uvicorn, `backend/game` (#23) | Pi, native venv | systemd | #25–#27 |
| Game database | SQLite file `/var/lib/nature-guess/game.db` ([schema](#game-database-sqlite)) | Pi | (file used by the API) | #24 |
| Web UI | Static HTML/CSS/JS, served by the API | Built into the API, runs in the player's browser | — | #28, #33, #34 |
| Analytics and alerts | Python scripts | Pi, native venv | cron / systemd timers | #36, #38 |
| External data | Open Data Euskadi, Open-Meteo, OSM | Internet, called by the API | — | #30, #37 |

### Where each component runs

| | Raspberry Pi (station) | Team laptop |
|---|---|---|
| **In the park / demo** | Everything | Nothing required. Optionally opens Grafana or the UI in a browser |
| **Development** | The real station, for hardware work (#7–#11) | The Compose stack (same file as the Pi) + daemon in **simulated mode** (#14) + API with auto-reload |
| **Network needs** | None for the core. HTTPS (443) outbound for external data and notifications | Same |

The laptop runs the exact same Compose file, so whoever works on the API or the
UI does not need the Pi: the simulated daemon publishes the same JSON on the
same topics.

### Ports

| Port | Service | Who connects | Exposed to |
|------|---------|--------------|------------|
| 1883 | Mosquitto | Daemon, Telegraf, API, scripts | **Localhost only** on the Pi. LAN access with username/password only while debugging |
| 8086 | InfluxDB | Telegraf, Grafana, API, scripts | Localhost (the UI is for the team) |
| 3000 | Grafana | Station keeper, demo | LAN |
| 8000 | API + web UI | Players' phones | LAN. A QR code on the station holds the URL |

### Network in the field

Players' phones must reach the Pi. In the park there is no shared Wi-Fi, so
the **Pi runs its own access point** (NetworkManager hotspot, e.g. SSID
`NatureGuess`, UI at `http://10.42.0.1:8000`). The phones then have no internet
through the Pi, which is fine because the game does not need it. External data
is fetched only when the Pi itself has an uplink (campus Wi-Fi, Ethernet or a
USB-tethered phone). Setting this up belongs to #31 and #40. It will not be
validated in a park: the field test (#41) is
[out of the MVP](product-backlog.md#cut-on-3-december).

**Time:** with no internet there is no NTP. The Pi 5 has a built-in RTC that
needs a backup battery (#31). Without it, timestamps after a reboot in the park
are wrong.

## Main flows

### (a) Telemetry: sensor → MQTT → InfluxDB → Grafana

```mermaid
sequenceDiagram
    autonumber
    participant S as Sensors
    participant D as Station daemon
    participant B as Mosquitto
    participant T as Telegraf
    participant I as InfluxDB
    participant G as Grafana
    loop every 10 s
        D->>S: read each sensor 5 times
        D->>D: validate (#14), median, build JSON
        D->>B: publish nature-guess/v1/station-01/telemetry (QoS 0)
        B->>T: deliver (subscribed to nature-guess/v1/+/telemetry)
        T->>I: write sensor_reading (tags device, location; fields temperature, humidity, light, distance)
    end
    G->>I: Flux query (dashboard refresh)
    I-->>G: series
```

- The interval (10 s) and the samples per reading (5) are daemon settings.
  10 s gives 8 640 points per day per field, which is trivial for InfluxDB.
- `null` values are not written: a failed sensor leaves a gap in the graph
  instead of a fake 0.
- Telegraf buffers writes if InfluxDB restarts. QoS 0 is enough for periodic
  telemetry: losing one reading in a hundred does not matter, and `seq` shows it.

**InfluxDB mapping** (compatible with the #12 sample data and dashboard):

| JSON | InfluxDB |
|------|----------|
| — | measurement `sensor_reading` |
| `station_id` | tag `device` |
| `spot_id` | tag `location` |
| `simulated` | tag `simulated` (`true`/`false`) |
| `values.temperature`, `.humidity`, `.light`, `.distance` | fields with the same names (`null` → not written) |
| `ts` | timestamp |
| `seq`, `status`, `v` | not stored |

### (b) Game: UI → API → SQLite → UI

```mermaid
sequenceDiagram
    autonumber
    participant U as Web UI (phone)
    participant A as API + game logic
    participant Q as SQLite
    participant B as Mosquitto
    participant D as Station daemon
    U->>A: POST /api/sessions {nickname, difficulty}
    A->>Q: upsert player, insert session (question order)
    A-->>U: session id + first question
    U->>A: POST /api/sessions/{id}/guesses {question, value}
    A->>A: validate guess (422 if invalid)
    A->>B: publish .../cmd/measure {request_id, quantity}
    B->>D: deliver
    D->>D: 5 samples, median
    D->>B: publish .../reply/measure {request_id, reading}
    B->>A: deliver (timeout 3 s → void round)
    A->>A: score with backend/game (#23)
    A->>Q: insert round, update session
    A->>B: publish .../cmd/feedback {result}
    B->>D: LED + buzzer pattern
    A-->>U: reveal: real value, score, streak, bonus
    U->>A: GET /api/leaderboard?scope=spot&period=today
    A->>Q: query best session per player
    A-->>U: top 10 + own position
```

- The real value is read **when the guess is submitted** (game design, #4),
  so the API asks the daemon for a fresh reading instead of using the last
  telemetry message, which can be 10 s old.
- If the daemon does not answer within **3 s**, or the reading for that
  quantity is not `ok`, the round is **void** (game design: it scores nothing
  and keeps the streak).
- The API only *publishes* feedback. The daemon shows it on the LED and the buzzer
  for 3 s (`station/rules/feedback.py`, #35). If the daemon is down, the round is still
  scored and the player just gets no LED.
- Readings for the "conditions" and history screens (#26) come from InfluxDB,
  not from MQTT.

The exact endpoints, bodies and errors of the game are in the
[game API contract](api-contract.md), and the API publishes them as OpenAPI
(#43).

## MQTT topics

Convention: **`nature-guess/v1/{station_id}/{kind}[/{name}]`**

- `nature-guess`: project prefix, so the broker can be shared without clashes.
- `v1`: contract version. A breaking change to a payload creates `v2` topics,
  so old and new code can coexist during the change.
- `{station_id}`: lowercase slug, e.g. `station-01`. The simulated daemon uses
  `simulator` (the same value as the `device` tag of the #12 sample data).
- All payloads are UTF-8 JSON. All timestamps are UTC ISO 8601 with `Z`.

| Topic | Direction | QoS | Retained | Payload |
|-------|-----------|-----|----------|---------|
| `nature-guess/v1/{station}/telemetry` | daemon → anyone | 0 | No | [Sensor reading](#sensor-reading-json), every 10 s |
| `nature-guess/v1/{station}/status` | daemon → anyone | 1 | **Yes** | `{"state": "online" \| "offline", "ts": "..."}`. `offline` is the daemon's MQTT *last will*, so a crash is visible |
| `nature-guess/v1/{station}/health` | daemon → anyone | 0 | No | `{"ts", "cpu_temp_c", "load_1m", "mem_used_pct", "disk_used_pct"}`, every 60 s (#20) |
| `nature-guess/v1/{station}/cmd/measure` | API → daemon | 1 | No | `{"request_id": "...", "quantity": "temperature" \| "humidity" \| "light" \| "distance"}` |
| `nature-guess/v1/{station}/reply/measure` | daemon → API | 1 | No | Sensor reading **plus** `request_id`. All four values are measured; the API uses the one it asked for |
| `nature-guess/v1/{station}/cmd/feedback` | API → daemon | 1 | No | `{"result": "whisperer" \| "hit" \| "miss" \| "void" \| "idle"}` (patterns from the game design) |
| `nature-guess/v1/{station}/cmd/display` | API → daemon | 1 | No | `{"line1": "...", "line2": "..."}`, max 16 characters each (LCD, #11, Should) |
| `nature-guess/v1/{station}/alert` | alert job → notifier | 1 | No | `{"ts", "severity", "message"}` (#38, #39, Could) |

Typical subscriptions: Telegraf `nature-guess/v1/+/telemetry` and
`nature-guess/v1/+/health`; the daemon `nature-guess/v1/{station}/cmd/#`; the
API `nature-guess/v1/{station}/reply/#` and `.../status`.

## Sensor reading JSON

The formal contract is the JSON Schema
[`schemas/sensor-reading.schema.json`](schemas/sensor-reading.schema.json)
(draft 2020-12). The daemon must produce it, and the API and Telegraf can rely
on it. Example: [`schemas/examples/sensor-reading.json`](schemas/examples/sensor-reading.json).

```json
{
  "v": 1,
  "station_id": "station-01",
  "spot_id": "dona-casilda",
  "ts": "2026-11-17T09:15:00.000Z",
  "seq": 1842,
  "simulated": false,
  "values": { "temperature": 14.6, "humidity": 81.0, "light": 5230.0, "distance": null },
  "status": { "temperature": "ok", "humidity": "ok", "light": "ok", "distance": "out_of_range" }
}
```

| Field | Type | Meaning |
|-------|------|---------|
| `v` | `1` | Schema version |
| `station_id`, `spot_id` | slug | Who measured and where. `spot_id` is the id of the `spots` table (seeded from the OSM list, #30) |
| `ts` | UTC ISO 8601 | Time of the reading |
| `seq` | integer ≥ 0 | Counter per daemon run, to detect lost messages |
| `simulated` | boolean | `true` in simulated mode (#14). The UI and dashboards can tell real from fake data |
| `values.*` | number or `null` | Median of the samples, in **°C, % RH, lux, cm**. `null` when the status is not `ok` |
| `status.*` | `ok`, `out_of_range`, `error`, `unavailable` | Validation result per sensor (#14) |
| `request_id` | string | Only in `reply/measure` |

**Rules:**

- The units are fixed by the field name and are never sent. A different unit
  would be a new field.
- A value is non-null **if and only if** its status is `ok`. Consumers never
  have to guess whether a 0 is real.
- Keys are always present, even when a sensor is missing (`null` +
  `unavailable`).
- Adding an optional field is not a breaking change (`v` stays 1). Removing or
  renaming one, or changing a unit, is a breaking change (`v: 2` and `v2` topics).

## Game database (SQLite)

The game data (not time series) lives in one SQLite file on the Pi, path from
`GAME_DB_PATH` (default `/var/lib/nature-guess/game.db`). Code:
[`backend/storage/`](../backend/storage/) (#24). The API (#27) uses only the
`GameRepository` methods, never raw SQL.

### Pending dependencies

Search the code for `DEPENDENCY(#` to find each hook point.

| Issue | What is missing | Hook point | What to do |
|-------|-----------------|------------|------------|
| **#40** systemd/cron | Nothing runs the daily backup yet | [`storage/backup.py`](../backend/storage/backup.py) (the crontab line is in its docstring) | Add the cron job, and run `python -m storage.init_db` once at install time |
| Team | The play spots are a proposal of 5 parks from the OSM list (#30) | [`storage/seed/spots.json`](../backend/storage/seed/spots.json) | Confirm or change them, then re-run `init_db` (spots are updated in place) |

### Schema

```mermaid
erDiagram
    players ||--o{ sessions : plays
    spots ||--o{ sessions : "played at"
    sessions ||--|{ rounds : has
    players {
        INTEGER id PK
        TEXT nickname UK "3-16 chars, case-insensitive"
        TEXT created_at
    }
    spots {
        TEXT id PK "slug = spot_id of the readings"
        TEXT name
        REAL lat
        REAL lon
        TEXT osm_id "optional, e.g. way/28192022"
        TEXT created_at
    }
    sessions {
        INTEGER id PK
        TEXT public_id UK "random, the id of the API (0002)"
        INTEGER player_id FK
        TEXT spot_id FK
        TEXT difficulty "easy | normal | hard"
        TEXT question_order "JSON array"
        TEXT status "active | finished | abandoned"
        TEXT started_at
        TEXT finished_at "set only when finished"
        INTEGER total
        INTEGER whisperer_count
        INTEGER best_streak
    }
    rounds {
        INTEGER id PK
        INTEGER session_id FK
        INTEGER round_number "1..N, unique per session"
        TEXT question
        REAL guess
        REAL actual "NULL = void round"
        INTEGER void
        INTEGER base_score "0-100"
        INTEGER hit
        INTEGER whisperer
        INTEGER streak
        REAL multiplier
        INTEGER bonus
        INTEGER points
        TEXT created_at
    }
```

- **`public_id`** (migration 0002, #27) is the only session id the API shows:
  8 random hex characters, so nobody can guess another player's session.
- **One row per round** stores everything `game.GameSession.play()` returns,
  so a session can be replayed or audited. The issue's "rounds/guesses" are
  one table. The spot of a round is the spot of its session.
- **The session summary** (`total`, `whisperer_count`, `best_streak`) is
  computed from its rounds by SQL when the session finishes. The leaderboard
  reads it without summing rounds every time.
- **Constraints in the database**, not only in Python: nickname length and
  case-insensitive uniqueness, spot slug and coordinates, allowed difficulty,
  question and status values, `finished_at` set only when finished, and
  `actual` NULL only when the round is void. Foreign keys are on
  (`PRAGMA foreign_keys = ON`). Deleting a player deletes their sessions and
  rounds (the keeper's tool for offensive nicknames).
- **Timestamps** are UTC text `2026-11-17T09:15:00.000Z`, the same format as
  the readings. They compare correctly as text.
- **WAL mode:** reading the leaderboard does not block saving a round, and
  backups can run while the API is up.

### Leaderboard query

One query serves the four views of the game design (all spots or one spot ×
all-time or today):

1. Only **finished** sessions, filtered by `spot_id` and by `finished_at` in
   `[since, until)`. "Today" is the **Europe/Madrid** calendar day, converted
   to UTC by `day_bounds()`.
2. The **best session of each player** in that view (window function
   `ROW_NUMBER() OVER (PARTITION BY player_id …)`).
3. Ranked by total, then Nature Whisperer rounds, then the earlier finish.

`leaderboard(limit=10)` gives the top 10 and `leaderboard_position(nickname)`
gives the player's own rank to show below it. Indexes:
`sessions(status, finished_at, spot_id)` and `sessions(player_id, started_at)`.

Sessions still `active` 15 minutes after their start are marked `abandoned` by
`abandon_stale_sessions()`. They stay in the player's history and never reach
the leaderboard.

### Migrations

- Numbered SQL files in `backend/storage/migrations/` (`0001_initial.sql`, …).
- The applied version is SQLite's `PRAGMA user_version`. `connect()` applies
  any newer file, each in one transaction with its version bump.
- **Never edit a migration that is already merged.** Add the next number.
- `python -m storage.init_db` (from `backend/`) creates or migrates the file
  and loads the spots. It can be run again safely.

### Backups

- `python -m storage.backup --dest /var/backups/nature-guess --keep 14` writes
  `game-YYYYMMDD-HHMMSS.db` with SQLite's **online backup API**, which is safe
  while the API writes. A plain file copy could catch a half-written page.
- It keeps the newest 14 copies and deletes the rest.
- It runs **daily at 03:15 by cron**, added in #40 (see the table above).
- To restore: stop the API, replace `game.db` with a copy, start the API.
- The SD card is a single point of failure. For the demo, also copy the
  latest backup to a laptop (`scp`) before going to the park.

## Decision records

Short records in the form *context → options → decision → consequences*.

### ADR-1: FastAPI rather than Flask for the REST API

- **Context:** the API must publish OpenAPI documentation (#25, #43), validate
  every input (guesses, nicknames), and wait up to 3 s for an MQTT reply
  without blocking other players.
- **Options:** Flask (familiar, minimal, OpenAPI only through extensions such
  as `flask-smorest`); FastAPI (OpenAPI and Swagger UI generated from the code,
  validation with Pydantic models, native `async`).
- **Decision:** **FastAPI** with Uvicorn.
- **Consequences:** #43 is mostly free, because the docs at `/docs` come from
  the code. The Pydantic model of the sensor reading mirrors the JSON Schema
  above. The team has to learn type hints and `async` basics. The pure game
  logic (`backend/game`) does not depend on the framework.

### ADR-2: InfluxDB + Grafana rather than ThingsBoard

- **Context:** we need a time-series store and dashboards for the readings
  (US-10, US-11, US-13), on a Raspberry Pi that also runs the game.
- **Options:** ThingsBoard (all-in-one IoT platform: device registry, MQTT,
  storage, dashboards, rules); InfluxDB 2 + Grafana (time-series database plus
  a dashboard tool).
- **Decision:** **InfluxDB 2 + Grafana**, already running with sample data in #12.
- **Consequences:** both are light on the Pi (ThingsBoard is a Java service
  with PostgreSQL and needs about 1 GB of RAM or more). Each part can be
  replaced on its own. Dashboards are versioned as JSON in
  `deploy/grafana/dashboards`. We have to write the ingestion ourselves, which
  is a Telegraf config file (#18). Device management and rule chains are not
  needed for one station.

### ADR-3: Docker for third-party services, native for our Python code

- **Context:** the Pi must start everything at boot (#40). The team develops on
  Windows and macOS laptops without the hardware.
- **Options:** everything in Docker; everything native (apt + systemd); a mix.
- **Decision:** **mix.** Mosquitto, Telegraf, InfluxDB and Grafana run in
  Docker Compose (`deploy/docker-compose.yml`, extended from #12). The station
  daemon, the API and the scripts run natively in the venv from #5, under
  systemd.
- **Consequences:**
  - The same Compose file runs on every laptop and on the Pi, so infrastructure
    is identical in development and production, with no version drift.
  - The daemon keeps direct access to GPIO and I2C, which avoids running a
    privileged container with device mounts.
  - The API is easy to debug with auto-reload.
  - Boot order: Docker containers use `restart: unless-stopped`, and the systemd
    units of the daemon and the API wait for `docker.service` and retry the MQTT
    connection.

### ADR-4: Front-end stack: static HTML + vanilla JavaScript, no build step

- **Context:** the UI is a few mobile screens (play, leaderboard, history,
  map). It must load from the Pi with no internet (no CDNs in the park) and be
  maintainable by the whole team.
- **Options:** a SPA framework with a build step (React or Vue with Vite);
  server-rendered templates (Jinja2); static HTML + vanilla JS (ES modules)
  calling the JSON API.
- **Decision:** **static HTML + CSS + vanilla JavaScript ES modules**, served by
  FastAPI as static files from `frontend/`. Small libraries (Leaflet for #34)
  are **vendored** in the repository, not loaded from a CDN.
- **Consequences:** no Node toolchain on the Pi or in CI. Anyone can edit a
  page and refresh. The UI only consumes the documented API, the same one
  Swagger shows. If the UI grows beyond a few screens we would miss
  components and state management, which is acceptable for the MVP scope. The
  map tiles still need internet, so the map (#34, Should) degrades to a list of
  spots when offline.

### ADR-5: Telegraf for ingestion rather than a custom Python service

- **Context:** #18 moves the MQTT telemetry into InfluxDB.
- **Options:** a Python service (`paho-mqtt` + `influxdb-client`); Telegraf
  with the `mqtt_consumer` input, JSON v2 parser and `influxdb_v2` output.
- **Decision:** **Telegraf**, one more service in the Compose file.
- **Consequences:** no code to maintain. Buffering and reconnection come built
  in. The JSON-to-InfluxDB mapping above is a short config file. Validation
  happens in the daemon (#14), before publishing. Custom processing (anomaly
  detection, #39) subscribes to MQTT on its own, so it does not need to live in
  the ingestion.

## Repository layout

| Folder | Contents after this design |
|--------|----------------------------|
| `station/` | Daemon: sensor abstraction with simulated mode (#14), MQTT publisher (#17), actuator commands (#22, #35), setup scripts (#5) |
| `backend/` | `game/` pure logic (#23), FastAPI app (#25–#27), SQLite access (#24), external data (#37), analytics and alert scripts (#36, #38) |
| `frontend/` | Static UI served by the API (#28, #33, #34, #42) |
| `deploy/` | Compose stack (Mosquitto, Telegraf, InfluxDB, Grafana), Grafana dashboards, systemd units and cron jobs (#40) |
| `docs/` | This document, `schemas/`, and the other design documents |

## Open points

| Question | Resolved in |
|----------|-------------|
| Access point and uplink on the Pi 5 at the same time (one radio), or a USB Wi-Fi dongle | #31, #40 |
| RTC backup battery for correct time offline | #31 |
| Mosquitto users and passwords for LAN debugging (`.env` + password file) | #16 |
| Daemon interval and samples per reading, after measuring sensor noise | #7–#9, #17 |
| Retention policy of the `sensor-data` bucket (e.g. 90 days) | #18 |
