-- Core ground work (family rework).
-- pg_trgm: substring / fuzzy matching for search (a tsvector matches whole
-- words only).
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Small named settings and state for the whole instance (one JSON value per
-- key): what used to be one JSON file each under brain/_system/.
CREATE TABLE kv (
    key        text PRIMARY KEY,
    value      jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- The same, per person (what used to be single JSON files in a user's folder).
-- `owner` is the account's name, or a shared store such as "_household".
CREATE TABLE user_kv (
    owner      text NOT NULL,
    key        text NOT NULL,
    value      jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, key)
);
