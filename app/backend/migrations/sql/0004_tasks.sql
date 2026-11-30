-- Tasks (was Tasks/tasks.json) and archived completed tasks
-- (was Tasks/tasks_history.json). `owner` is the account name or "_household".
-- `data` is the whole task record; see services/store/collection.py.
CREATE TABLE tasks (
    owner text NOT NULL,
    id    text NOT NULL,
    ord   integer NOT NULL,
    data  jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);

CREATE TABLE task_history (
    owner text NOT NULL,
    id    text NOT NULL,
    ord   integer NOT NULL,
    data  jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);
