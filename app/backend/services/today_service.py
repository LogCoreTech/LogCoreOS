"""The Today screen: one summary of what matters for this person today.

Every part respects the person's switched-off modules and the family rules
(their own records plus the family's; a Kid sees only their own money).
"""

from datetime import date, timedelta
from typing import Any

from services import auth_service, family_scope
from services.store.events import EVENTS
from services.store.tasks import TASKS

_PRIORITY_RANK = {"High": 0, "Medium": 1, "Low": 2}
_EVENT_DAYS = 7
_DATES_DAYS = 30
_UP_NEXT_MAX = 50


def _mine_to_do(user: dict, task: dict) -> bool:
    """A private task of theirs, or a family task that is theirs to do."""
    if task.get("scope") != "family":
        return True
    return task.get("assigned_to") == user["name"] or (
        task.get("owner") == user["name"] and not task.get("assigned_to")
    )


def _tasks(user: dict, today: date) -> dict[str, Any]:
    today_s = today.isoformat()
    soon_s = (today + timedelta(days=_EVENT_DAYS)).isoformat()
    open_tasks = [
        t
        for t in family_scope.listing(TASKS.rows, user, "all")
        if t.get("status") == "pending" and _mine_to_do(user, t)
    ]

    def key(t: dict) -> tuple:
        return (
            t.get("due_date") or "9999",
            t.get("due_time") or "99:99",
            _PRIORITY_RANK.get(t.get("priority"), 1),
            t["title"],
        )

    overdue = sorted(
        (t for t in open_tasks if t.get("due_date") and t["due_date"] < today_s), key=key
    )
    due_today = sorted((t for t in open_tasks if t.get("due_date") == today_s), key=key)
    coming = sorted(
        (t for t in open_tasks if t.get("due_date") and today_s < t["due_date"] <= soon_s), key=key
    )
    undated_high = [t for t in open_tasks if not t.get("due_date") and t.get("priority") == "High"]
    return {
        "overdue": overdue[:10],
        "today": due_today[:10],
        "coming": coming[:10],
        "important": sorted(undated_high, key=key)[:5],
        "open_count": len(open_tasks),
    }


def _events(user: dict, today: date) -> list[dict[str, Any]]:
    start, end = today.isoformat(), (today + timedelta(days=_EVENT_DAYS)).isoformat()
    out = []
    for event in family_scope.listing(EVENTS.rows, user, "all"):
        first = event.get("start_date") or ""
        last = event.get("end_date") or first
        if first and first <= end and last >= start:
            out.append(event)
    return sorted(out, key=lambda e: (e.get("start_date", ""), e.get("start_time") or ""))[:15]


def _up_next(user: dict, today: date) -> list[dict[str, Any]]:
    """Timed events from today through the week, soonest first: the Up next
    panel picks the next one (and the one after) by the person's own clock.
    Today's earlier ones are included; the screen skips what has ended."""
    start, end = today.isoformat(), (today + timedelta(days=_EVENT_DAYS)).isoformat()
    timed = [
        e
        for e in family_scope.listing(EVENTS.rows, user, "all")
        if e.get("start_time")
        and not e.get("all_day")
        and start <= (e.get("start_date") or "") <= end
    ]
    timed.sort(key=lambda e: (e["start_date"], e["start_time"], e.get("title", "")))
    return timed[:_UP_NEXT_MAX]


def _money(user: dict) -> list[dict[str, Any]]:
    from services import finance_service

    out = []
    for book in finance_service.list_visible_books(
        user["name"], user.get("feature_role", "member"), user.get("role") == "admin"
    ):
        store = finance_service.store_for_annotated(book, user["name"])
        caps = book.get("_caps") or {}
        if book.get("_access") == "contribute" and not caps.get("see_balances"):
            continue
        summary = finance_service.book_summary(store, book)
        out.append(
            {
                "id": book["id"],
                "name": book.get("name", ""),
                "icon": book.get("icon") or "",
                "family": store == finance_service.pool_for(),
                "owner": "" if store == finance_service.pool_for() else store,
                "total_cents": summary["total_cents"],
            }
        )
    return out


def summary(user: dict, today: date | None = None) -> dict[str, Any]:
    today = today or auth_service.today_for_user(user["name"])
    off = set(user.get("disabled_modules") or [])
    out: dict[str, Any] = {"date": today.isoformat(), "name": user["name"]}
    if "tasks" not in off:
        out["tasks"] = _tasks(user, today)
    if "calendar" not in off:
        out["events"] = _events(user, today)
        out["up_next"] = _up_next(user, today)
    if "contacts" not in off:
        from services import people_reminders

        out["dates"] = people_reminders.upcoming(user, days=_DATES_DAYS, today=today)
    if "finance" not in off:
        out["money"] = _money(user)
    return out
