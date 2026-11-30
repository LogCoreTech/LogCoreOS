-- Contacts (was Contacts/contacts.json per person and the household pool's).
-- Mine or Family like tasks: see services/store/scoped.py.
CREATE TABLE contacts (
    id    text PRIMARY KEY,
    owner text NOT NULL,
    scope text NOT NULL CHECK (scope IN ('private', 'family')),
    ord   integer NOT NULL,
    data  jsonb NOT NULL
);
CREATE INDEX contacts_owner_idx ON contacts (owner) WHERE scope = 'private';
CREATE INDEX contacts_family_idx ON contacts (ord) WHERE scope = 'family';
CREATE INDEX contacts_self_of_idx ON contacts ((data ->> 'self_of')) WHERE data ? 'self_of';

-- Logged calls, visits and notes per contact (was Contacts/interactions.json).
CREATE TABLE contact_interactions (
    owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
    PRIMARY KEY (owner, id)
);
