-- Calendar events (was Calendar/events.json) and goals (was Goals/goals.json).
-- Same shape as tasks: see services/store/collection.py.
CREATE TABLE events (
    owner text NOT NULL,
    id    text NOT NULL,
    ord   integer NOT NULL,
    data  jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

CREATE TABLE goals (
    owner text NOT NULL,
    id    text NOT NULL,
    ord   integer NOT NULL,
    data  jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);
