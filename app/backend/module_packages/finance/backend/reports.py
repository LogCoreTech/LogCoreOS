"""Finance reports — all values computed on read from transaction shards.

The monthly report and net worth. (P&L and the tax summary were removed with
the 2026-11-15 family-only conversion.)
"""

import re

from services import finance_service
from services.finance_planning_service import month_end

# month_end() itself lives in services/finance_planning_service.py, not here
# — that file must stay core (scheduler.py's job_finance_nightly imports it
# directly), and this pure calendar helper had no reason to force a
# core-file dependency on this module package.


def _month_transactions(store_user: str, book: dict, month: str) -> list[dict]:
    if not re.fullmatch(r"\d{4}-\d{2}", month or ""):
        raise ValueError(f"Invalid month: {month!r} (expected YYYY-MM)")
    year, month_num = int(month[:4]), int(month[5:7])
    items, _total = finance_service.list_transactions(
        store_user,
        book["id"],
        date_from=f"{month}-01",
        date_to=month_end(year, month_num),
        limit=100000,
    )
    return items


def monthly_report(store_user: str, book: dict, month: str) -> dict:
    """Income vs expenses + per-category breakdown for one calendar month."""
    transactions = _month_transactions(store_user, book, month)
    # A Transfer leg moves money between two books/accounts, not into or out
    # of the world — excluded from gross income/expense the same way it's
    # excluded from every other report below, so a transfer never inflates
    # either figure or shows up as a phantom category entry.
    transactions = [t for t in transactions if not t.get("transfer_pair_id")]

    income = sum(t["amount_cents"] for t in transactions if t["amount_cents"] > 0)
    expenses = sum(t["amount_cents"] for t in transactions if t["amount_cents"] < 0)

    by_category: dict[str, dict] = {}
    for t in transactions:
        name = t.get("category") or ""
        bucket = by_category.setdefault(
            name, {"category": name, "income_cents": 0, "expense_cents": 0, "count": 0}
        )
        if t["amount_cents"] > 0:
            bucket["income_cents"] += t["amount_cents"]
        else:
            bucket["expense_cents"] += t["amount_cents"]
        bucket["count"] += 1

    categories = sorted(
        by_category.values(),
        key=lambda c: (c["expense_cents"], -c["income_cents"]),
    )
    return {
        "month": month,
        "income_cents": income,
        "expense_cents": expenses,
        "net_cents": income + expenses,
        "transaction_count": len(transactions),
        "categories": categories,
    }


def net_worth(viewer: str, viewer_role: str, is_admin: bool) -> dict:
    """Total across all visible books' active accounts (caps-aware in the
    sharing phase — books whose access level hides balances get skipped).

    Grouped per-currency rather than blended into one number — summing raw
    cents across books with different `currency` fields (e.g. a USD book and
    a EUR book) without a conversion step would produce a meaningless total.
    A real FX-conversion version is a separate, larger backlog item; this is
    the correctness fix for what "total" can honestly mean without one.
    """
    books = finance_service.list_visible_books(viewer, viewer_role, is_admin)
    entries = []
    totals_by_currency: dict[str, int] = {}
    for book in books:
        # Contribute access without the see_balances cap never leaks totals
        if book.get("_access") == "contribute" and not (book.get("_caps") or {}).get(
            "see_balances"
        ):
            continue
        store_user = finance_service.store_for_annotated(book, viewer)
        summary = finance_service.book_summary(store_user, book)
        currency = book.get("currency", "USD")
        entries.append(
            {
                "book_id": book["id"],
                "name": book["name"],
                "icon": book.get("icon", "💰"),
                "currency": currency,
                "total_cents": summary["total_cents"],
                "_owner": book.get("_owner"),
            }
        )
        totals_by_currency[currency] = totals_by_currency.get(currency, 0) + summary["total_cents"]
    return {"totals_by_currency": totals_by_currency, "books": entries}
