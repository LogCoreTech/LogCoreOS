-- Time blocks: a repeating stretch of a person's week ("Available, Mon-Fri
-- 7:00-19:00"), shown on the calendar behind their events. Mine or Family,
-- the same row shape as events (see services/store/scoped.py).
CREATE TABLE time_blocks (
    id    text PRIMARY KEY,
    owner text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('private', 'family')),
    ord   integer NOT NULL,
    data  jsonb NOT NULL
);
CREATE INDEX time_blocks_owner_idx ON time_blocks (owner) WHERE scope = 'private';
CREATE INDEX time_blocks_family_idx ON time_blocks (ord) WHERE scope = 'family';
