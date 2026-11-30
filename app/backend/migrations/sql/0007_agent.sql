-- AI chat and agent state: recent runs, paused turns, the chat session list.
-- Same shape as tasks (see services/store/collection.py).
CREATE TABLE agent_runs (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

CREATE TABLE agent_pending_turns (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

CREATE TABLE chat_sessions (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);
