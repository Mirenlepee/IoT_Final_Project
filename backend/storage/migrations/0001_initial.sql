-- 0001: initial game schema (#24). Rules from docs/game-design.md (#4).
-- Timestamps are UTC text in ISO 8601 with milliseconds and "Z"
-- (2026-11-17T09:15:00.000Z), the same format as the sensor readings (#13),
-- so they sort and compare correctly as plain text.

CREATE TABLE players (
    id          INTEGER PRIMARY KEY,
    -- Nickname only, no personal data. Case-insensitive: "Ane" and "ane" are the same player.
    nickname    TEXT    NOT NULL UNIQUE COLLATE NOCASE
                CHECK (length(nickname) BETWEEN 3 AND 16),
    created_at  TEXT    NOT NULL
);

CREATE TABLE spots (
    -- Slug, the same value as spot_id in the sensor readings (e.g. "dona-casilda").
    id          TEXT    PRIMARY KEY CHECK (id GLOB '[a-z0-9]*' AND id NOT GLOB '*[^a-z0-9-]*'),
    name        TEXT    NOT NULL,
    lat         REAL    NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lon         REAL    NOT NULL CHECK (lon BETWEEN -180 AND 180),
    -- Where the spot came from, e.g. "way/28192022" in OpenStreetMap (#30). Optional.
    osm_id      TEXT,
    created_at  TEXT    NOT NULL
);

CREATE TABLE sessions (
    id              INTEGER PRIMARY KEY,
    player_id       INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    spot_id         TEXT    NOT NULL REFERENCES spots(id),
    difficulty      TEXT    NOT NULL CHECK (difficulty IN ('easy', 'normal', 'hard')),
    -- JSON array of the questions in the order they are asked, drawn at the start.
    question_order  TEXT    NOT NULL CHECK (json_valid(question_order)),
    status          TEXT    NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'finished', 'abandoned')),
    started_at      TEXT    NOT NULL,
    finished_at     TEXT,
    -- Summary, filled when the session finishes (computed from its rounds).
    total           INTEGER NOT NULL DEFAULT 0,
    whisperer_count INTEGER NOT NULL DEFAULT 0,
    best_streak     INTEGER NOT NULL DEFAULT 0,
    CHECK ((status = 'finished') = (finished_at IS NOT NULL))
);

-- Leaderboards read only finished sessions, by time and spot.
CREATE INDEX sessions_leaderboard ON sessions (status, finished_at, spot_id);
CREATE INDEX sessions_player ON sessions (player_id, started_at);

CREATE TABLE rounds (
    id            INTEGER PRIMARY KEY,
    session_id    INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    round_number  INTEGER NOT NULL CHECK (round_number >= 1),
    question      TEXT    NOT NULL CHECK (question IN
                  ('light', 'temperature', 'humidity', 'distance_object', 'distance_you')),
    guess         REAL    NOT NULL,
    -- NULL when the station could not measure: the round is void.
    actual        REAL,
    void          INTEGER NOT NULL CHECK (void IN (0, 1)),
    base_score    INTEGER NOT NULL CHECK (base_score BETWEEN 0 AND 100),
    hit           INTEGER NOT NULL CHECK (hit IN (0, 1)),
    whisperer     INTEGER NOT NULL CHECK (whisperer IN (0, 1)),
    streak        INTEGER NOT NULL CHECK (streak >= 0),
    multiplier    REAL    NOT NULL,
    bonus         INTEGER NOT NULL CHECK (bonus >= 0),
    points        INTEGER NOT NULL CHECK (points >= 0),
    created_at    TEXT    NOT NULL,
    UNIQUE (session_id, round_number),
    CHECK ((void = 1) = (actual IS NULL))
);
