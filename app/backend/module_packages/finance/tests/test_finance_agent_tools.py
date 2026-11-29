"""Tests for the 9 finance tools that moved into
module_packages/finance/backend/agent_tools.py when finance/ converted
(2026-08-28) — resolved via agent_service._execute_tool's module-dispatch
fallback (still core; routes here via this package's own execute()). No
pre-existing test coverage of these tools' actual execution logic existed
before this conversion (only their schemas, unfiltered by disabled_modules,
which is the enforcement gap this conversion closed — see
tests/test_finance_module_conversion.py for the gating tests themselves),
so this file is new, not moved."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from services import agent_service, auth_service, finance_service, mod_store_service


@pytest.fixture()
def users(brain):
    mod_store_service.mark_installed("finance", by="tester")
    alice = auth_service.create_user("alice@example.com", "password123", "Alice", role="admin")
    bob = auth_service.create_user("bob@example.com", "password123", "Bob")
    yield {"alice": alice, "bob": bob}
    auth_service._revoked_jtis.clear()


def test_list_finance_books_tool_includes_balances(users):
    finance_service.create_book("Alice", name="Main", created_by="Alice")

    result = agent_service._execute_tool("list_finance_books", {}, users["alice"])

    assert any(b["name"] == "Main" for b in result)
    assert "balances" in result[0]


def test_list_finance_transactions_tool_returns_error_for_missing_book(users):
    result = agent_service._execute_tool(
        "list_finance_transactions", {"book_id": "does-not-exist"}, users["alice"]
    )
    assert "error" in result


def test_add_finance_transaction_tool_logs_expense(users):
    book = finance_service.create_book("Alice", name="Ledger", created_by="Alice")
    account = finance_service.add_account(
        "Alice", book["id"], {"name": "Checking", "type": "checking"}
    )

    result = agent_service._execute_tool(
        "add_finance_transaction",
        {"book_id": book["id"], "account_id": account["id"], "amount_cents": -2500},
        users["alice"],
    )

    assert result["amount_cents"] == -2500


def test_add_finance_transaction_tool_blocks_read_only_access(users):
    book = finance_service.create_book("Alice", name="Private", created_by="Alice")
    account = finance_service.add_account(
        "Alice", book["id"], {"name": "Checking", "type": "checking"}
    )
    finance_service.update_access(
        "Alice",
        book["id"],
        shared_with=[{"target": "Bob", "access": "read"}],
    )
    finance_service.respond_share("Bob", "Alice", book["id"], True)

    result = agent_service._execute_tool(
        "add_finance_transaction",
        {"book_id": book["id"], "account_id": account["id"], "amount_cents": -1000},
        users["bob"],
    )
    assert "error" in result


def test_add_finance_transaction_tool_contribute_expense_only_cap(users):
    book = finance_service.create_book("Alice", name="Capped", created_by="Alice")
    account = finance_service.add_account(
        "Alice", book["id"], {"name": "Checking", "type": "checking"}
    )
    finance_service.update_access(
        "Alice",
        book["id"],
        shared_with=[{"target": "Bob", "access": "contribute", "caps": {"add": ["expense"]}}],
    )
    finance_service.respond_share("Bob", "Alice", book["id"], True)

    # Allowed: an expense.
    result = agent_service._execute_tool(
        "add_finance_transaction",
        {"book_id": book["id"], "account_id": account["id"], "amount_cents": -500},
        users["bob"],
    )
    assert result["amount_cents"] == -500

    # Blocked: income isn't in the cap.
    result = agent_service._execute_tool(
        "add_finance_transaction",
        {"book_id": book["id"], "account_id": account["id"], "amount_cents": 500},
        users["bob"],
    )
    assert "error" in result


def test_categorize_transaction_tool_learns_rule_for_imported_tx(users):
    book = finance_service.create_book("Alice", name="Ledger2", created_by="Alice")
    account = finance_service.add_account(
        "Alice", book["id"], {"name": "Checking", "type": "checking"}
    )
    tx = finance_service.add_transaction(
        "Alice",
        book,
        {
            "date": "2026-08-28",
            "amount_cents": -999,
            "account_id": account["id"],
            "payee": "COFFEE SHOP",
            "source": "csv",
        },
        created_by="Alice",
    )

    result = agent_service._execute_tool(
        "categorize_transaction",
        {"book_id": book["id"], "tx_id": tx["id"], "category": "Dining"},
        users["alice"],
    )

    assert result["category"] == "Dining"


def test_get_finance_report_tool_returns_monthly_report(users):
    book = finance_service.create_book("Alice", name="ReportBook", created_by="Alice")
    account = finance_service.add_account(
        "Alice", book["id"], {"name": "Checking", "type": "checking"}
    )
    finance_service.add_transaction(
        "Alice",
        book,
        {"date": "2026-08-01", "amount_cents": -100, "account_id": account["id"]},
        created_by="Alice",
    )

    result = agent_service._execute_tool(
        "get_finance_report", {"book_id": book["id"], "month": "2026-08"}, users["alice"]
    )

    assert result["expense_cents"] == -100


def test_get_balance_projection_tool_returns_itemized_breakdown(users):
    book = finance_service.create_book("Alice", name="ProjBook", created_by="Alice")
    account = finance_service.add_account(
        "Alice",
        book["id"],
        {"name": "Checking", "type": "checking", "opening_balance_cents": 10000},
    )

    result = agent_service._execute_tool(
        "get_balance_projection",
        {"book_id": book["id"], "account_id": account["id"], "date": "2026-12-01"},
        users["alice"],
    )

    assert "projected_cents" in result


def test_get_budget_status_tool_returns_error_for_missing_book(users):
    result = agent_service._execute_tool(
        "get_budget_status", {"book_id": "does-not-exist"}, users["alice"]
    )
    assert "error" in result
