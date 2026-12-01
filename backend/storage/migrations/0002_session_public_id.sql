-- 0002: opaque public id of each session (#27, docs/api-contract.md "Ids are
-- opaque strings"). The API exposes this random id, never the integer key, so
-- nobody can guess another player's session and answer its questions.
-- Existing rows keep NULL (they were created before the API existed).

ALTER TABLE sessions ADD COLUMN public_id TEXT;
CREATE UNIQUE INDEX sessions_public_id ON sessions (public_id);
