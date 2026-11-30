"""Warranty reminders for the things in a home: 30 days before a warranty
ends and on the day, to the home's people (a private home: its owner; a
family home: every Parent with Homes on). Sent once each."""

import logging
from datetime import date, timedelta

from services.store import user_kv
from services.store.homes import HOMES

logger = logging.getLogger("logcore.homes")

_DAYS_AHEAD = 30
_SENT_KEY = "home_reminders_sent"


def _recipients(owner: str, scope: str) -> list[dict]:
    from services import auth_service, family_scope, features_service

    out = []
    for account in auth_service.all_users():
        if scope == "private" and account["name"] != owner:
            continue
        if scope == "family" and not family_scope.is_parent(account):
            continue
        disabled = features_service.get_effective_disabled(
            account.get("feature_role", "member"),
            account.get("disabled_modules", []),
            user_name=account["name"],
            enabled_modules=account.get("enabled_modules"),
        )
        if "homes" not in disabled:
            out.append(account)
    return out


def due(today: date) -> list[dict]:
    """(home, thing, days left) for warranties ending today or in 30 days."""
    from services import db

    rows = db.fetch_all("SELECT owner, scope, data FROM homes")
    out = []
    for row in rows:
        home = row["data"]
        for thing in home.get("things") or []:
            until = thing.get("warranty_until")
            if not until:
                continue
            left = (date.fromisoformat(until) - today).days
            if left in (0, _DAYS_AHEAD):
                out.append({"row": row, "home": home, "thing": thing, "left": left})
    return out


def run(today: date | None = None) -> int:
    from services.suggestions_service import notify_user

    today = today or date.today()
    sent = 0
    for item in due(today):
        home, thing, left = item["home"], item["thing"], item["left"]
        title = (
            f"🧾 The warranty on the {thing['name']} ends today"
            if left == 0
            else f"🧾 The warranty on the {thing['name']} ends in {left} days"
        )
        body = f"{home['name']}" + (f" · {thing['room']}" if thing.get("room") else "")
        key = f"{thing['id']}:{thing['warranty_until']}:{left}"
        for account in _recipients(item["row"]["owner"], item["row"]["scope"]):
            try:
                already = user_kv.get(account["name"], _SENT_KEY, {})
                if key in already:
                    continue
                notify_user(account["name"], title, body, source="homes", url="/homes")
                already[key] = today.isoformat()
                cutoff = (today - timedelta(days=400)).isoformat()
                user_kv.set(
                    account["name"], _SENT_KEY, {k: v for k, v in already.items() if v >= cutoff}
                )
                sent += 1
            except Exception:
                logger.exception("warranty reminder failed for %r", account.get("name"))
    return sent
