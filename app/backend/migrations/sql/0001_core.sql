-- Core ground work (family rework, stage 0).
-- pg_trgm: substring / fuzzy matching for search (a tsvector matches whole
-- words only). Small settings and state that used to be one JSON file each
-- under brain/_system/ live in `kv`.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE kv (
    key        text PRIMARY KEY,
    value      jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
