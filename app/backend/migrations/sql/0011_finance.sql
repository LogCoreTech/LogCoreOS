-- Money (was the Finance/ folder in each person's and the household's Brain).
-- The list of books and a person's finance preferences live in user_kv.
-- Everything stored per book is one row here: `name` is "transactions_<year>",
-- "rules", "budgets", "recurring" or "planned"; `data` is that document as the
-- file held it. Receipts (images, PDFs) stay files under Finance/books/<id>/.
CREATE TABLE finance_docs (
    owner      text NOT NULL,
    book_id    text NOT NULL,
    name       text NOT NULL,
    data       jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, book_id, name)
);
