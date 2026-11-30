-- Tasks (was Tasks/tasks.json) and archived completed tasks
-- (was Tasks/tasks_history.json).
--
-- A task is Mine or Family: `scope` says which, `owner` is the account that
-- made it. `data` is the whole task record. See services/store/scoped.py.
CREATE TABLE tasks (
    id    text PRIMARY KEY,
    owner text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('private', 'family')),
    ord   integer NOT NULL,
    data  jsonb NOT NULL
);
CREATE INDEX tasks_owner_idx ON tasks (owner) WHERE scope = 'private';
CREATE INDEX tasks_family_idx ON tasks (ord) WHERE scope = 'family';

-- Archive of completed tasks, per list ("_household" = the family's), oldest
-- first. See services/store/collection.py.
CREATE TABLE task_history (
    owner text NOT NULL,
    id    text NOT NULL,
    ord   integer NOT NULL,
    data  jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);
