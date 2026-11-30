"""Birthday and anniversary reminders for the people in the address book.

Each morning everyone who can see a contact (their own private contacts plus
the family's) and has Contacts switched on gets a notice a week before a
birthday or anniversary and on the day. Each notice is sent once per person,
contact, kind and year (`user_kv` key "people_reminders_sent").

`upcoming(user, days)` is the same list for screens (the Today screen).
"""

import logging
from datetime import date, timedelta
from typing import Any

from services import contacts_service
from services.store import user_kv

logger = logging.getLogger("logcore.people")

DAYS_AHEAD = 7
_SENT_KEY = "people_reminders_sent"
_KINDS = (("birthday", "🎂", "birthday"), ("anniversary", "💍", "anniversary"))


def _next_occurrence(iso: str, today: date) -> tuple[date, int | None] | None:
    """The next date (today or later) this month-day comes round, and how many
    years it will be then (None when the year given is a placeholder)."""
    try:
        original = date.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    for year in (today.year, today.year + 1):
        try:
            when = date(year, original.month, original.day)
        except ValueError:  # 29 February in a common year: the 28th
            when = date(year, 2, 28)
        if when >= today:
            years = year - original.year if original.year > 1900 else None
            return when, years
    return None


def _visible_contacts(user: dict) -> list[dict]:
    return contacts_service.list_visible_contacts(
        user["name"], user.get("feature_role", "member"), user.get("role") == "admin"
    )


def upcoming(user: dict, days: int = 30, today: date | None = None) -> list[dict[str, Any]]:
    """Birthdays and anniversaries in the next `days` days for this person,
    soonest first."""
    today = today or date.today()
    out = []
    for contact in _visible_contacts(user):
        for field, icon, label in _KINDS:
            found = _next_occurrence(contact.get(field) or "", today)
            if not found:
                continue
            when, years = found
            in_days = (when - today).days
            if in_days > days:
                continue
            out.append(
                {
                    "contact_id": contact["id"],
                    "name": contact.get("name", ""),
                    "kind": field,
                    "icon": icon,
                    "label": label,
                    "date": when.isoformat(),
                    "in_days": in_days,
                    "years": years,
                    "relationship": contact.get("relationship"),
                }
            )
    out.sort(key=lambda r: (r["in_days"], r["name"]))
    return out


def _message(item: dict) -> tuple[str, str]:
    who = item["name"]
    nth = f" ({item['years']})" if item["years"] else ""
    if item["in_days"] == 0:
        return f"{item['icon']} {who}'s {item['label']} is today{nth}", "Don't forget to reach out."
    when = date.fromisoformat(item["date"]).strftime("%A, %B %-d")
    return (
        f"{item['icon']} {who}'s {item['label']} is in {item['in_days']} days{nth}",
        f"It's on {when}.",
    )


def run(today: date | None = None) -> int:
    """Send today's reminders. Returns how many were sent. Never raises."""
    from services import auth_service, features_service
    from services.suggestions_service import notify_user

    today = today or date.today()
    sent = 0
    for account in auth_service.all_users():
        try:
            disabled = features_service.get_effective_disabled(
                account.get("feature_role", "member"),
                account.get("disabled_modules", []),
                user_name=account["name"],
                enabled_modules=account.get("enabled_modules"),
            )
            if "contacts" in disabled:
                continue
            already = user_kv.get(account["name"], _SENT_KEY, {})
            for item in upcoming(account, days=DAYS_AHEAD, today=today):
                if item["in_days"] not in (0, DAYS_AHEAD):
                    continue
                key = f"{item['contact_id']}:{item['kind']}:{item['date']}:{item['in_days']}"
                if key in already:
                    continue
                title, body = _message(item)
                notify_user(account["name"], title, body, source="people", url="/contacts")
                already[key] = today.isoformat()
                sent += 1
            # Keep the record small: forget anything older than a year.
            cutoff = (today - timedelta(days=366)).isoformat()
            already = {k: v for k, v in already.items() if v >= cutoff}
            user_kv.set(account["name"], _SENT_KEY, already)
        except Exception:
            logger.exception("people reminders failed for %r", account.get("name"))
    return sent
