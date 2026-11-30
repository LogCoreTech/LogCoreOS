-- Notifications, trash, dashboards and dashboard templates: one row per
-- record, same shape as tasks (see services/store/collection.py).
CREATE TABLE notifications (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

CREATE TABLE trash (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

CREATE TABLE dashboards (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

-- owner "_global" = templates every account can use.
CREATE TABLE dashboard_templates (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);
