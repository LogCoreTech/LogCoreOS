"""Finance module Phase A: books, accounts, transactions, shards, balances, reports."""

import pytest

from module_packages.finance.backend import reports as finance_reports
from services import finance_service as svc
from services.file_service import finance_books_path, finance_tx_path


@pytest.fixture()
def book(brain):
    return svc.create_book("Alice", name="Family budget", created_by="Alice")


@pytest.fixture()
def checking(brain, book):
    return svc.add_account(
        "Alice",
        book["id"],
        {"name": "Checking", "type": "checking", "opening_balance_cents": 100_00},
    )


def _tx(account_id, amount, date="2026-07-01", category="", **kw):
    return {
        "date": date,
        "amount_cents": amount,
        "account_id": account_id,
        "category": category,
        **kw,
    }


# ---------------------------------------------------------------------------
# Books
# ---------------------------------------------------------------------------


def test_create_book_defaults(brain, book):
    assert book["currency"] == "USD"
    assert any(c["name"] == "Groceries" for c in book["categories"])
    assert book["accounts"] == []
    assert not book["archived"]


def test_other_users_books_invisible(brain):
    other = svc.create_book("Bob", name="Bobs money", created_by="Bob")
    assert svc.find_book("Alice", "member", False, other["id"]) is None
    visible = svc.list_visible_books("Alice", "member", False)
    assert other["id"] not in [b["id"] for b in visible]


def test_pool_books_read_for_members_edit_for_admins(brain):
    pool_book = svc.create_book("_household", name="House fund", created_by="Admin")
    found_member = svc.find_book("Alice", "member", False, pool_book["id"])
    assert found_member is not None
    store, _b, access = found_member
    assert store == "_household"
    assert access == "read"

    _s, _b, admin_access = svc.find_book("Admin", "member", True, pool_book["id"])
    assert admin_access == "edit"

    annotated = svc.list_visible_books("Alice", "member", False)
    entry = next(b for b in annotated if b["id"] == pool_book["id"])
    assert entry["_owner"] == "household"
    assert entry["_access"] == "read"


def test_book_validation(brain):
    with pytest.raises(ValueError):
        svc.create_book("Alice", name="", created_by="Alice")
    with pytest.raises(ValueError):
        svc.create_book("Alice", name="X", created_by="Alice", currency="DOLLARS")
    with pytest.raises(ValueError):
        svc.create_book(
            "Alice",
            name="X",
            created_by="Alice",
            categories=[{"name": "A", "kind": "expense"}, {"name": "a", "kind": "income"}],
        )


# ---------------------------------------------------------------------------
# Transactions: cents integrity, shards, cross-year moves
# ---------------------------------------------------------------------------


def test_amount_must_be_integer_cents(brain, book, checking):
    for bad in (0, 45.99, "45", True, None):
        with pytest.raises(ValueError):
            svc.add_transaction("Alice", book, _tx(checking["id"], bad), "Alice")


def test_category_and_account_validation(brain, book, checking):
    with pytest.raises(ValueError):
        svc.add_transaction("Alice", book, _tx(checking["id"], -100, category="Nope"), "Alice")
    with pytest.raises(ValueError):
        svc.add_transaction("Alice", book, _tx("not-an-account", -100), "Alice")
    # Uncategorized ("") is always allowed
    tx = svc.add_transaction("Alice", book, _tx(checking["id"], -100), "Alice")
    assert tx["category"] == ""
    assert tx["created_by"] == "Alice"
    assert tx["source"] == "manual"


def test_transactions_shard_by_year(brain, book, checking):
    svc.add_transaction("Alice", book, _tx(checking["id"], -500, date="2025-12-31"), "Alice")
    svc.add_transaction("Alice", book, _tx(checking["id"], -700, date="2026-01-01"), "Alice")
    assert finance_tx_path("Alice", book["id"], 2025).exists()
    assert finance_tx_path("Alice", book["id"], 2026).exists()
    items, total = svc.list_transactions("Alice", book["id"])
    assert total == 2
    assert [t["date"] for t in items] == ["2026-01-01", "2025-12-31"]  # newest first


def test_cross_year_date_edit_moves_shards(brain, book, checking):
    tx = svc.add_transaction("Alice", book, _tx(checking["id"], -500, date="2026-01-15"), "Alice")
    updated = svc.update_transaction("Alice", book, tx["id"], {"date": "2025-11-30"})
    assert updated["date"] == "2025-11-30"
    shard_2026 = svc._read_shard("Alice", book["id"], 2026)
    shard_2025 = svc._read_shard("Alice", book["id"], 2025)
    assert shard_2026["transactions"] == []
    assert [t["id"] for t in shard_2025["transactions"]] == [tx["id"]]
    # Still findable and only once
    _items, total = svc.list_transactions("Alice", book["id"])
    assert total == 1


def test_transaction_filters(brain, book, checking):
    savings = svc.add_account("Alice", book["id"], {"name": "Savings", "type": "savings"})
    svc.add_transaction(
        "Alice",
        book,
        _tx(checking["id"], -4599, category="Groceries", payee="Kroger"),
        "Alice",
    )
    svc.add_transaction("Alice", book, _tx(savings["id"], 250_000, category="Salary"), "Alice")
    by_account, _ = svc.list_transactions("Alice", book["id"], account_id=savings["id"])
    assert len(by_account) == 1 and by_account[0]["amount_cents"] == 250_000
    by_cat, _ = svc.list_transactions("Alice", book["id"], category="Groceries")
    assert len(by_cat) == 1
    by_q, _ = svc.list_transactions("Alice", book["id"], query="kroger")
    assert len(by_q) == 1


def test_removing_category_relabels_transactions(brain, book, checking):
    svc.add_transaction("Alice", book, _tx(checking["id"], -100, category="Dining"), "Alice")
    new_cats = [c for c in book["categories"] if c["name"] != "Dining"]
    updated_book = svc.update_book("Alice", book["id"], {"categories": new_cats})
    assert not any(c["name"] == "Dining" for c in updated_book["categories"])
    items, _ = svc.list_transactions("Alice", book["id"])
    assert items[0]["category"] == ""


# ---------------------------------------------------------------------------
# Transaction tags (2026-08-29) — registered into tags_service.py's shared
# vocabulary, feeding the app-wide search bar's tag facet. Deliberately
# scoped to Transactions only, not Budgets/Invoices/Clients — see
# module_packages/finance/manifest.py's own docstring for why.
# ---------------------------------------------------------------------------


def test_add_transaction_with_tags_registers_shared_vocabulary(brain, book, checking):
    from services import tags_service

    tx = svc.add_transaction(
        "Alice", book, _tx(checking["id"], -100, tags=["deductible", "q3"]), "Alice"
    )
    assert set(tx["tags"]) == {"deductible", "q3"}
    assert set(tags_service.get_tags("Alice")) == {"deductible", "q3"}


def test_add_transaction_without_tags_has_empty_list(brain, book, checking):
    tx = svc.add_transaction("Alice", book, _tx(checking["id"], -100), "Alice")
    assert tx["tags"] == []


def test_update_transaction_registers_new_tags(brain, book, checking):
    from services import tags_service

    tx = svc.add_transaction("Alice", book, _tx(checking["id"], -100), "Alice")
    svc.update_transaction("Alice", book, tx["id"], {"tags": ["reimbursable"]})
    assert "reimbursable" in tags_service.get_tags("Alice")


# ---------------------------------------------------------------------------
# Balances + net worth (always computed)
# ---------------------------------------------------------------------------


def test_balance_math(brain, book, checking):
    svc.add_transaction("Alice", book, _tx(checking["id"], 250_000), "Alice")
    svc.add_transaction("Alice", book, _tx(checking["id"], -45_99), "Alice")
    fresh = svc.get_book("Alice", book["id"])
    summary = svc.book_summary("Alice", fresh)
    assert summary["balances"][checking["id"]] == 100_00 + 250_000 - 45_99
    assert summary["total_cents"] == 100_00 + 250_000 - 45_99


def test_archived_account_excluded_from_total(brain, book, checking):
    cash = svc.add_account(
        "Alice",
        book["id"],
        {"name": "Cash", "type": "cash", "opening_balance_cents": 50_00},
    )
    svc.update_account("Alice", book["id"], cash["id"], {"archived": True})
    fresh = svc.get_book("Alice", book["id"])
    summary = svc.book_summary("Alice", fresh)
    assert summary["balances"][cash["id"]] == 50_00  # still computed
    assert summary["total_cents"] == 100_00  # but excluded from the rollup


def test_net_worth_across_own_and_pool(brain, book, checking):
    pool_book = svc.create_book("_household", name="House", created_by="Admin")
    svc.add_account(
        "_household",
        pool_book["id"],
        {"name": "Joint", "type": "checking", "opening_balance_cents": 300_00},
    )
    result = finance_reports.net_worth("Alice", "member", False)
    assert result["totals_by_currency"] == {"USD": 100_00 + 300_00}
    assert len(result["books"]) == 2


def test_net_worth_groups_by_currency_instead_of_blending(brain, book, checking):
    eur_book = svc.create_book("Alice", name="Europe trip", created_by="Alice", currency="EUR")
    svc.add_account(
        "Alice",
        eur_book["id"],
        {"name": "Reisekonto", "type": "checking", "opening_balance_cents": 50_00},
    )
    result = finance_reports.net_worth("Alice", "member", False)
    assert result["totals_by_currency"] == {"USD": 100_00, "EUR": 50_00}


# ---------------------------------------------------------------------------
# Accounts lifecycle
# ---------------------------------------------------------------------------


def test_account_delete_blocked_with_transactions(brain, book, checking):
    svc.add_transaction("Alice", book, _tx(checking["id"], -100), "Alice")
    assert svc.account_has_transactions("Alice", book["id"], checking["id"])
    empty = svc.add_account("Alice", book["id"], {"name": "Empty", "type": "cash"})
    assert not svc.account_has_transactions("Alice", book["id"], empty["id"])
    assert svc.delete_account("Alice", book["id"], empty["id"])


def test_archived_account_rejects_new_transactions(brain, book, checking):
    svc.update_account("Alice", book["id"], checking["id"], {"archived": True})
    fresh = svc.get_book("Alice", book["id"])
    with pytest.raises(ValueError):
        svc.add_transaction("Alice", fresh, _tx(checking["id"], -100), "Alice")


def test_delete_book_removes_shard_dir(brain, book, checking):
    svc.add_transaction("Alice", book, _tx(checking["id"], -100), "Alice")
    assert svc.has_transactions("Alice", book["id"])
    assert svc.delete_book("Alice", book["id"])
    assert svc.list_books("Alice") == []
    assert not finance_tx_path("Alice", book["id"], 2026).parent.exists()


# ---------------------------------------------------------------------------
# Monthly report
# ---------------------------------------------------------------------------


def test_monthly_report_math(brain, book, checking):
    svc.add_transaction(
        "Alice",
        book,
        _tx(checking["id"], 250_000, date="2026-07-01", category="Salary"),
        "Alice",
    )
    svc.add_transaction(
        "Alice",
        book,
        _tx(checking["id"], -45_99, date="2026-07-05", category="Groceries"),
        "Alice",
    )
    svc.add_transaction(
        "Alice",
        book,
        _tx(checking["id"], -20_00, date="2026-07-08", category="Groceries"),
        "Alice",
    )
    # Different month — must not appear
    svc.add_transaction(
        "Alice",
        book,
        _tx(checking["id"], -999_99, date="2026-06-30", category="Shopping"),
        "Alice",
    )
    report = finance_reports.monthly_report("Alice", book, "2026-07")
    assert report["income_cents"] == 250_000
    assert report["expense_cents"] == -(45_99 + 20_00)
    assert report["net_cents"] == 250_000 - 45_99 - 20_00
    assert report["transaction_count"] == 3
    groceries = next(c for c in report["categories"] if c["category"] == "Groceries")
    assert groceries["expense_cents"] == -(45_99 + 20_00)
    assert groceries["count"] == 2

    with pytest.raises(ValueError):
        finance_reports.monthly_report("Alice", book, "July 2026")


# ---------------------------------------------------------------------------
# Guest role default + m007
# ---------------------------------------------------------------------------


def test_guest_role_finance_disabled_by_default(brain):
    from services import mod_store_service
    from services.features_service import get_effective_disabled

    # finance is now an optional module (converted 2026-08-28) — without
    # marking it installed, get_effective_disabled()'s own not-installed
    # union would disable it for member too, for the wrong reason (same
    # issue "team"'s own conversion first surfaced in test_features.py).
    # This test is specifically about the guest-off default (_guest_map()'s
    # unconditional override), which install state doesn't affect either way.
    mod_store_service.mark_installed("finance", by="tester")

    assert "finance" in get_effective_disabled("guest", [])
    assert "finance" not in get_effective_disabled("member", [])


def test_m007_disables_finance_for_existing_guest_role(brain):
    from migrations.runner import m007_finance_guest_disabled
    from services.file_service import read_json, write_json

    features_file = brain / "_system" / "features.json"
    write_json(
        features_file,
        {"profile": "personal", "roles": {"member": {"tasks": True}, "guest": {"tasks": True}}},
    )
    m007_finance_guest_disabled(brain)
    data = read_json(features_file)
    assert data["roles"]["guest"]["finance"] is False
    assert "finance" not in data["roles"]["member"]  # member untouched

    # Idempotent — an admin re-enabling finance for guests must stick
    data["roles"]["guest"]["finance"] = True
    write_json(features_file, data)
    m007_finance_guest_disabled(brain)
    assert read_json(features_file)["roles"]["guest"]["finance"] is True


# ---------------------------------------------------------------------------
# Seed categories (Phase 1 item 5)
# ---------------------------------------------------------------------------


def test_personal_book_seed_defaults(brain):
    b = svc.create_book("Alice", name="Home", created_by="Alice")
    names = {c["name"] for c in b["categories"]}
    assert "Groceries" in names and "Salary" in names
    assert "Payroll" not in names  # removed business bucket


# ---------------------------------------------------------------------------
# Asset linking on transactions (asset_id) + cross-book asset activity query
# ---------------------------------------------------------------------------


def test_transaction_asset_id_persists_and_updates(brain, book, checking):
    tx = svc.add_transaction(
        "Alice",
        book["id"],
        _tx(checking["id"], -5_00, asset_id="asset-1"),
        created_by="Alice",
    )
    assert tx["asset_id"] == "asset-1"
    updated = svc.update_transaction("Alice", book["id"], tx["id"], {"asset_id": None})
    assert updated["asset_id"] is None
    updated = svc.update_transaction("Alice", book["id"], tx["id"], {"asset_id": "asset-2"})
    assert updated["asset_id"] == "asset-2"
    # An unrelated PATCH must not clear the link
    updated = svc.update_transaction("Alice", book["id"], tx["id"], {"notes": "unrelated"})
    assert updated["asset_id"] == "asset-2"


def test_bulk_add_defaults_asset_id_none(brain, book, checking):
    recs = svc.bulk_add_transactions(
        "Alice",
        book["id"],
        [_tx(checking["id"], -1_00)],
        created_by="Alice",
        source="csv",
    )
    assert recs[0]["asset_id"] is None


def test_list_transactions_for_asset_scoped_to_visible_books(brain, book, checking):
    svc.add_transaction(
        "Alice",
        book["id"],
        _tx(checking["id"], -5_00, asset_id="asset-1"),
        created_by="Alice",
    )
    svc.add_transaction("Alice", book["id"], _tx(checking["id"], -3_00), created_by="Alice")
    mine = svc.list_transactions_for_asset("Alice", "member", False, "asset-1")
    assert len(mine) == 1
    assert mine[0]["book_id"] == book["id"]
    assert mine[0]["book_name"] == "Family budget"
    # Another user must never see transactions from a book not visible to them
    assert svc.list_transactions_for_asset("Bob", "member", False, "asset-1") == []


def test_list_transactions_for_asset_includes_pool_books(brain):
    pool_book = svc.create_book("_household", name="House fund", created_by="Admin")
    acct = svc.add_account("_household", pool_book["id"], {"name": "Cash", "type": "cash"})
    svc.add_transaction(
        "_household",
        pool_book["id"],
        _tx(acct["id"], -7_00, asset_id="asset-9"),
        created_by="Admin",
    )
    seen = svc.list_transactions_for_asset("Alice", "member", False, "asset-9")
    assert len(seen) == 1
    assert seen[0]["book_name"] == "House fund"


# ---------------------------------------------------------------------------
# Last-opened-book prefs (2026-08-15)
# ---------------------------------------------------------------------------


def test_last_book_id_defaults_to_none(brain):
    assert svc.get_last_book_id("Alice") is None


def test_set_and_get_last_book_id(brain, book):
    svc.set_last_book_id("Alice", book["id"])
    assert svc.get_last_book_id("Alice") == book["id"]


def test_last_book_id_can_be_cleared(brain, book):
    svc.set_last_book_id("Alice", book["id"])
    svc.set_last_book_id("Alice", None)
    assert svc.get_last_book_id("Alice") is None


# ---------------------------------------------------------------------------
# update_access / set_account_sync_state — race-safety (fixed 2026-09-07)
# ---------------------------------------------------------------------------


def test_update_access_survives_concurrent_simplefin_sync(brain, monkeypatch):
    """The actual demonstrated bug: job_simplefin_sync runs automatically every
    12h and writes synced_balance_cents via set_account_sync_state() — landing in
    the same books.json an admin's update_access() call revokes a share on. Both
    functions did an unlocked load-mutate-save; a widened race window (via a
    slowed _save) reproduces a lost update without the fix and must not with it."""
    import threading
    import time

    from services import auth_service

    auth_service.create_user("bob@example.com", "password1", "Bob")
    book = svc.create_book("Alice", name="Family budget", created_by="Alice")
    account = svc.add_account("Alice", book["id"], {"name": "Checking"})

    real_save = svc._save

    def slow_save(store_user, data):
        time.sleep(0.01)
        real_save(store_user, data)

    monkeypatch.setattr(svc, "_save", slow_save)

    def revoke():
        svc.update_access("Alice", book["id"], hidden_from=["Bob"])

    def sync():
        svc.set_account_sync_state("Alice", book["id"], account["id"], 12345)

    threads = [threading.Thread(target=revoke), threading.Thread(target=sync)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    data = svc._load("Alice")
    reloaded_book = next(b for b in data["books"] if b["id"] == book["id"])
    reloaded_account = next(a for a in reloaded_book["accounts"] if a["id"] == account["id"])
    # Both concurrent writes must have landed — neither silently reverted the other.
    assert reloaded_book["hidden_from"] == ["Bob"]
    assert reloaded_account["synced_balance_cents"] == 12345
