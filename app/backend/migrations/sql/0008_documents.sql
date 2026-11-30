-- The index of everything written in markdown: notes, journal entries and
-- (later) library pages, people's profile pages and AI memory files.
--
-- The FILE stays the source of truth for the text. This table holds what a
-- file cannot: a stable id (so renaming or moving a note keeps its tags and
-- links), whether it is Mine or Family, its tags, whether it is archived,
-- and a search index over title and text. A row whose file is gone is
-- removed by the reconcile pass; a file with no row gets one.
CREATE TABLE documents (
    id           text PRIMARY KEY,
    kind         text NOT NULL,   -- note | folder | journal | library | profile | memory
    store        text NOT NULL,   -- which USERS/<store>/ folder holds the file
    path         text NOT NULL,   -- inside that kind's folder, without ".md"
    owner        text NOT NULL,   -- the account it belongs to ('' when nobody in particular)
    scope        text NOT NULL DEFAULT 'private' CHECK (scope IN ('private', 'family')),
    title        text NOT NULL DEFAULT '',
    tags         jsonb NOT NULL DEFAULT '[]'::jsonb,
    archived     boolean NOT NULL DEFAULT false,
    journal_date date,
    person_id    text,
    status       text,
    meta         jsonb NOT NULL DEFAULT '{}'::jsonb,   -- front matter, when the file has any
    size         integer,
    mtime        double precision,
    indexed_at   timestamptz NOT NULL DEFAULT now(),
    tsv          tsvector,
    UNIQUE (kind, store, path)
);
CREATE INDEX documents_tsv_idx ON documents USING gin (tsv);
CREATE INDEX documents_title_trgm_idx ON documents USING gin (title gin_trgm_ops);
CREATE INDEX documents_store_idx ON documents (store, kind);
