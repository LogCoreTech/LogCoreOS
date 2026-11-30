"""Finance Transfers: a linked pair of transactions moving money between two
accounts, same book or cross-book. Router functions are imported and called
directly (mirrors test_simplefin_pool.py/test_features.py) since the
currency-match and access logic lives in router_transfers.py itself, not in
finance_service.py.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest
from fastapi import HTTPException

from module_packages.finance.backend import reports
from module_packages.finance.backend.router import TransactionUpdate
from module_packages.finance.backend.router import delete_transaction as single_tx_delete
from module_packages.finance.backend.router import update_transaction as single_tx_update
from module_packages.finance.backend.router_transfers import (
    TransferCreate,
    TransferUpdate,
    create_transfer,
    delete_transfer,
    update_transfer,
)
from services import auth_service
from services import finance_planning_service as planning
from services import finance_service as fin


@pytest.fixture()
def owner(brain):
    user = auth_service.create_user("owner@example.com", "password123", "Owner", role="admin")
    return user


@pytest.fixture()
def personal_book(brain, owner):
    book = fin.create_book("Owner", name="Household", created_by="Owner")
    fin.add_account(
        "Owner",
        book["id"],
        {"name": "Checking", "type": "checking", "opening_balance_cents": 100_000},
    )
    return fin.get_book("Owner", book["id"])


@pytest.fixture()
def savings_book(brain, owner):
    book = fin.create_book("Owner", name="Family Savings", created_by="Owner")
    fin.add_account(
        "Owner",
        book["id"],
        {"name": "Operating", "type": "checking", "opening_balance_cents": 50_000},
    )
    return fin.get_book("Owner", book["id"])


def _acct(book):
    return book["accounts"][0]["id"]


def test_cross_book_transfer_creates_both_legs_correctly(owner, personal_book, savings_book):
    result = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings_book["id"],
            to_account_id=_acct(savings_book),
            amount_cents=10_000,
            date="2026-08-14",
            notes="Owner injecting capital",
        ),
        owner,
    )
    from_tx, to_tx = result["from"], result["to"]

    assert from_tx["amount_cents"] == -10_000
    assert to_tx["amount_cents"] == 10_000
    assert from_tx["transfer_pair_id"] == to_tx["transfer_pair_id"]
    assert from_tx["transfer_peer_book_id"] == savings_book["id"]
    assert from_tx["transfer_peer_account_name"] == "Operating"
    assert to_tx["transfer_peer_book_id"] == personal_book["id"]
    assert to_tx["transfer_peer_account_name"] == "Checking"

    # Balances net correctly on both sides.
    personal_balances = fin.account_balances("Owner", fin.get_book("Owner", personal_book["id"]))
    savings_balances = fin.account_balances("Owner", fin.get_book("Owner", savings_book["id"]))
    assert personal_balances[_acct(personal_book)] == 100_000 - 10_000
    assert savings_balances[_acct(savings_book)] == 50_000 + 10_000


def test_same_book_transfer_is_the_degenerate_case(owner, personal_book):
    fin.add_account("Owner", personal_book["id"], {"name": "Savings", "type": "savings"})
    fresh = fin.get_book("Owner", personal_book["id"])
    savings_id = next(a["id"] for a in fresh["accounts"] if a["name"] == "Savings")

    result = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=personal_book["id"],
            to_account_id=savings_id,
            amount_cents=5_000,
            date="2026-08-14",
        ),
        owner,
    )
    assert result["from"]["transfer_peer_book_id"] == personal_book["id"]


def test_same_book_transfer_delete_removes_both_legs(owner, personal_book):
    """Regression for a real bug (2026-08-15): get_transaction_by_transfer_pair
    matched on transfer_pair_id alone, so looking it up twice for a same-book
    transfer (both legs share one store/workspace/book) returned the SAME
    transaction both times — delete_transfer then deleted the "from" leg,
    tried to delete it again for "to" (no-op, already gone), and the real
    "to" leg silently survived. Fixed by disambiguating on amount sign."""
    fin.add_account("Owner", personal_book["id"], {"name": "Savings", "type": "savings"})
    fresh = fin.get_book("Owner", personal_book["id"])
    savings_id = next(a["id"] for a in fresh["accounts"] if a["name"] == "Savings")

    created = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=personal_book["id"],
            to_account_id=savings_id,
            amount_cents=5_000,
            date="2026-08-15",
        ),
        owner,
    )
    pair_id = created["from"]["transfer_pair_id"]
    assert created["from"]["id"] != created["to"]["id"]

    delete_transfer(
        pair_id,
        from_book_id=personal_book["id"],
        to_book_id=personal_book["id"],
        current_user=owner,
    )
    assert fin.get_transaction("Owner", personal_book["id"], created["from"]["id"]) is None
    assert fin.get_transaction("Owner", personal_book["id"], created["to"]["id"]) is None


def test_same_book_transfer_update_moves_both_legs(owner, personal_book):
    """Same disambiguation bug as the delete case above, but for update: an
    unfixed version would apply the "to" update on top of the "from" leg
    twice, leaving one real leg untouched and stale."""
    fin.add_account("Owner", personal_book["id"], {"name": "Savings", "type": "savings"})
    fresh = fin.get_book("Owner", personal_book["id"])
    savings_id = next(a["id"] for a in fresh["accounts"] if a["name"] == "Savings")

    created = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=personal_book["id"],
            to_account_id=savings_id,
            amount_cents=5_000,
            date="2026-08-15",
        ),
        owner,
    )
    pair_id = created["from"]["transfer_pair_id"]

    updated = update_transfer(
        pair_id,
        TransferUpdate(
            from_book_id=personal_book["id"],
            to_book_id=personal_book["id"],
            amount_cents=9_000,
            notes="same-book correction",
        ),
        owner,
    )
    assert updated["from"]["amount_cents"] == -9_000
    assert updated["to"]["amount_cents"] == 9_000
    assert updated["from"]["notes"] == "same-book correction"
    assert updated["to"]["notes"] == "same-book correction"
    # Re-read from storage too — not just the returned dicts — to rule out a
    # regression where one leg's on-disk copy never actually got written.
    from_stored = fin.get_transaction("Owner", personal_book["id"], created["from"]["id"])
    to_stored = fin.get_transaction("Owner", personal_book["id"], created["to"]["id"])
    assert from_stored["amount_cents"] == -9_000
    assert to_stored["amount_cents"] == 9_000


def test_rejects_transfer_to_the_same_account(owner, personal_book):
    with pytest.raises(HTTPException) as exc:
        create_transfer(
            TransferCreate(
                from_book_id=personal_book["id"],
                from_account_id=_acct(personal_book),
                to_book_id=personal_book["id"],
                to_account_id=_acct(personal_book),
                amount_cents=100,
                date="2026-08-14",
            ),
            owner,
        )
    assert exc.value.status_code == 400


def test_rejects_mismatched_currency(owner, personal_book):
    eur_book = fin.create_book("Owner", name="Euro trip", created_by="Owner", currency="EUR")
    fin.add_account("Owner", eur_book["id"], {"name": "Cash", "type": "cash"})
    fresh = fin.get_book("Owner", eur_book["id"])

    with pytest.raises(HTTPException) as exc:
        create_transfer(
            TransferCreate(
                from_book_id=personal_book["id"],
                from_account_id=_acct(personal_book),
                to_book_id=eur_book["id"],
                to_account_id=fresh["accounts"][0]["id"],
                amount_cents=100,
                date="2026-08-14",
            ),
            owner,
        )
    assert exc.value.status_code == 400
    assert "currency" in exc.value.detail.lower()


def test_rejects_contribute_only_access_on_either_book(brain, owner, personal_book):
    """A Kid (contribute access in their own book) can't move money between
    books; transfers need full access to both."""
    kid_user = auth_service.create_user("kid@example.com", "password123", "Kid", role="member")
    auth_service.update_user(kid_user["id"], {"feature_role": "kid"})
    worker = auth_service.get_user_by_name("Kid")
    personal_book = fin.create_book("Kid", name="Allowance", created_by="Owner")
    fin.add_account("Kid", personal_book["id"], {"name": "Cash", "type": "cash"})
    personal_book = fin.get_book("Kid", personal_book["id"])
    savings = fin.create_book("Kid", name="Savings", created_by="Owner")
    fin.add_account("Kid", savings["id"], {"name": "Vault", "type": "savings"})
    fresh_savings = fin.get_book("Kid", savings["id"])

    with pytest.raises(HTTPException) as exc:
        create_transfer(
            TransferCreate(
                from_book_id=personal_book["id"],  # only contribute access here
                from_account_id=_acct(personal_book),
                to_book_id=savings["id"],
                to_account_id=fresh_savings["accounts"][0]["id"],
                amount_cents=100,
                date="2026-08-14",
            ),
            worker,
        )
    assert exc.value.status_code == 403


def test_reports_exclude_transfer_legs_from_gross_sums_and_categories(
    owner, personal_book, savings_book
):
    fin.add_transaction(
        "Owner",
        personal_book,
        {
            "date": "2026-08-14",
            "amount_cents": 20_000,
            "account_id": _acct(personal_book),
            "category": "Salary",
        },
        created_by="Owner",
    )
    create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings_book["id"],
            to_account_id=_acct(savings_book),
            amount_cents=10_000,
            date="2026-08-14",
        ),
        owner,
    )
    fresh = fin.get_book("Owner", personal_book["id"])
    report = reports.monthly_report("Owner", fresh, "2026-08")
    assert report["income_cents"] == 20_000  # the transfer leg's -10_000 never counted as expense
    assert report["expense_cents"] == 0
    assert "" not in [
        c["category"] for c in report["categories"]
    ]  # no phantom uncategorized bucket


def test_budget_status_excludes_transfer_legs(owner, personal_book):
    planning.set_budgets(
        "Owner",
        personal_book,
        [{"category": "Groceries", "monthly_limit_cents": 5_000}],
    )
    fin.add_transaction(
        "Owner",
        personal_book,
        {
            "date": "2026-08-14",
            "amount_cents": -1_000,
            "account_id": _acct(personal_book),
            "category": "Groceries",
        },
        created_by="Owner",
    )
    savings = fin.create_book("Owner", name="Savings", created_by="Owner")
    fin.add_account("Owner", savings["id"], {"name": "Vault", "type": "savings"})
    fresh_savings = fin.get_book("Owner", savings["id"])
    create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings["id"],
            to_account_id=fresh_savings["accounts"][0]["id"],
            amount_cents=4_500,
            date="2026-08-14",
        ),
        owner,
    )
    fresh = fin.get_book("Owner", personal_book["id"])
    status = planning.budget_status("Owner", fresh, "2026-08")
    groceries = next(b for b in status if b["category"] == "Groceries")
    assert groceries["spent_cents"] == 1_000  # not 5_500 — the transfer leg didn't count


def test_transfer_leg_never_false_matches_a_recurring_bill(owner, personal_book):
    """The whole reason on_transactions_added() is deliberately skipped for
    transfer legs: match_bill() is category-blind (account+sign+amount
    tolerance+date tolerance only)."""
    # Relative to today, not a hardcoded date — this only needs to land
    # inside upcoming_recurring()'s 30-day/3-day-grace window, not on any
    # specific calendar date (a fixed past date ages out of both).
    due = (date.today() + timedelta(days=5)).isoformat()
    planning.add_recurring(
        "Owner",
        personal_book,
        {
            "name": "Rent",
            "amount_cents": -10_000,
            "account_id": _acct(personal_book),
            "cadence": "monthly",
            "next_due": due,
        },
        created_by="Owner",
    )
    savings = fin.create_book("Owner", name="Savings", created_by="Owner")
    fin.add_account("Owner", savings["id"], {"name": "Vault", "type": "savings"})
    fresh_savings = fin.get_book("Owner", savings["id"])
    create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings["id"],
            to_account_id=fresh_savings["accounts"][0]["id"],
            amount_cents=10_000,
            date=due,
        ),
        owner,
    )
    upcoming = planning.upcoming_recurring("Owner", personal_book["id"], days=30)
    rent = next(r for r in upcoming["upcoming"] if r["name"] == "Rent")
    assert rent["next_due"] == due  # not advanced — the transfer leg never fed the bill matcher


def test_update_transfer_moves_both_legs_together(owner, personal_book, savings_book):
    created = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings_book["id"],
            to_account_id=_acct(savings_book),
            amount_cents=10_000,
            date="2026-08-14",
        ),
        owner,
    )
    pair_id = created["from"]["transfer_pair_id"]

    updated = update_transfer(
        pair_id,
        TransferUpdate(
            from_book_id=personal_book["id"],
            to_book_id=savings_book["id"],
            amount_cents=15_000,
            notes="corrected amount",
        ),
        owner,
    )
    assert updated["from"]["amount_cents"] == -15_000
    assert updated["to"]["amount_cents"] == 15_000
    assert updated["from"]["notes"] == "corrected amount"
    assert updated["to"]["notes"] == "corrected amount"


def test_delete_transfer_removes_both_legs(owner, personal_book, savings_book):
    created = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings_book["id"],
            to_account_id=_acct(savings_book),
            amount_cents=10_000,
            date="2026-08-14",
        ),
        owner,
    )
    pair_id = created["from"]["transfer_pair_id"]

    delete_transfer(
        pair_id,
        from_book_id=personal_book["id"],
        to_book_id=savings_book["id"],
        current_user=owner,
    )
    assert fin.get_transaction("Owner", personal_book["id"], created["from"]["id"]) is None
    assert fin.get_transaction("Owner", savings_book["id"], created["to"]["id"]) is None


def test_single_transaction_endpoints_reject_editing_a_transfer_leg_directly(
    owner, personal_book, savings_book
):
    created = create_transfer(
        TransferCreate(
            from_book_id=personal_book["id"],
            from_account_id=_acct(personal_book),
            to_book_id=savings_book["id"],
            to_account_id=_acct(savings_book),
            amount_cents=10_000,
            date="2026-08-14",
        ),
        owner,
    )

    with pytest.raises(HTTPException) as exc:
        single_tx_update(
            personal_book["id"],
            created["from"]["id"],
            TransactionUpdate(notes="sneaky direct edit"),
            owner,
        )
    assert exc.value.status_code == 409

    with pytest.raises(HTTPException) as exc:
        single_tx_delete(personal_book["id"], created["from"]["id"], owner)
    assert exc.value.status_code == 409


def test_a_leg_whose_other_half_lived_in_the_removed_business_workspace_is_editable(
    owner, personal_book
):
    """Transfers between the old personal and business workspaces are gone;
    the personal leg left behind has nothing to desync from, so it must not
    be stuck behind the 'edit the Transfer' lock forever."""
    orphan = fin.add_transaction(
        "Owner",
        personal_book,
        {
            "date": "2026-08-14",
            "amount_cents": -10_000,
            "account_id": _acct(personal_book),
        },
        created_by="Owner",
    )
    # What an old cross-workspace transfer leg looks like on disk (the field
    # is no longer written, but existing files still carry it).
    shard = fin._read_shard("Owner", personal_book["id"], 2026)
    for tx in shard["transactions"]:
        if tx["id"] == orphan["id"]:
            tx["transfer_pair_id"] = "old-pair"
            tx["transfer_peer_workspace"] = "business"
    fin._write_shard("Owner", personal_book["id"], 2026, shard)
    updated = single_tx_update(
        personal_book["id"], orphan["id"], TransactionUpdate(notes="tidy up"), owner
    )
    assert updated["notes"] == "tidy up"
    single_tx_delete(personal_book["id"], orphan["id"], owner)
    assert fin.get_transaction("Owner", personal_book["id"], orphan["id"]) is None
