-- One clock for the whole family app (owner, 2026-12-28): every account is set to
-- America/Chicago. Safe to run twice (same result); the app also forces the zone on
-- every read, so this only tidies the stored value.
UPDATE users SET data = data || '{"timezone": "America/Chicago"}'::jsonb
 WHERE data ->> 'timezone' IS DISTINCT FROM 'America/Chicago';
