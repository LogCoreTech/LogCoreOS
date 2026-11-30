-- Homes (was Homes/homes.json per person and the household pool's).
-- Mine or Family like tasks: see services/store/scoped.py. A home's rooms,
-- appliances, warranties and projects live in its `data`.
CREATE TABLE homes (
    id    text PRIMARY KEY,
    owner text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('private', 'family')),
    ord   integer NOT NULL,
    data  jsonb NOT NULL
);
CREATE INDEX homes_owner_idx ON homes (owner) WHERE scope = 'private';
