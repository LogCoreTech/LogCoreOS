-- Accounts (was brain/_system/auth.json).
-- `data` holds the whole account record exactly as the app uses it; id, name,
-- email and role are copied out so they can be looked up and kept unique.
-- `ord` keeps accounts in the order they were created.
CREATE TABLE users (
    id    text PRIMARY KEY,
    name  text NOT NULL,
    email text NOT NULL,
    role  text NOT NULL,
    ord   bigint GENERATED ALWAYS AS IDENTITY,
    data  jsonb NOT NULL
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));
CREATE UNIQUE INDEX users_name_key ON users (name);

-- Signed-out session tokens, kept until they would have expired anyway.
CREATE TABLE revoked_tokens (
    jti        text PRIMARY KEY,
    expires_at timestamptz NOT NULL
);
CREATE INDEX revoked_tokens_expires_at_idx ON revoked_tokens (expires_at);
