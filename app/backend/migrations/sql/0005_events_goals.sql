-- Calendar events (was Calendar/events.json) and goals (was Goals/goals.json).
-- Mine or Family, like tasks: see services/store/scoped.py.
CREATE TABLE events (
    id    text PRIMARY KEY,
    owner text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('private', 'family')),
    ord   integer NOT NULL,
    data  jsonb NOT NULL
);
CREATE INDEX events_owner_idx ON events (owner) WHERE scope = 'private';
CREATE INDEX events_family_idx ON events (ord) WHERE scope = 'family';

CREATE TABLE goals (
    id    text PRIMARY KEY,
    owner text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('private', 'family')),
    ord   integer NOT NULL,
    data  jsonb NOT NULL
);
CREATE INDEX goals_owner_idx ON goals (owner) WHERE scope = 'private';
CREATE INDEX goals_family_idx ON goals (ord) WHERE scope = 'family';
