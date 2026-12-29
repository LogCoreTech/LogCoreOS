"""Medicine dose plans for the baby (e.g. vitamin K drops on set dates).

A plan = one medicine plus dated doses, each with an amount ("4 drops"). One
JSON value in the family store (key "baby_med_plans_v1"). Nothing is deleted
(a plan is hidden and can be restored).

- Logging a medicine (baby_health.log_medicine) ticks the nearest unticked
  planned dose of the same medicine within MATCH_DAYS days of the day it was
  given. Hiding that record frees the dose; restoring it ticks again.
- A dose is `done`, `due` (today), `upcoming` (later) or `missed` (an earlier
  day, not ticked; a late log still ticks it inside the window).
- A reminder push has Given / Skip buttons; one follow-up push goes out FOLLOWUP_MINUTES later if the
  dose is still neither given nor skipped, then it stops (`respond()` handles the two buttons).
- `run_reminders()` (scheduler, every 15 min) pushes each due dose once to every
  non-guest account, from the plan's hour on the dose day (local time of the
  family) until 21:00 local. It never sends outside that window.
Plain facts only; nothing here gives medical advice."""

import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from module_packages.daily.backend import baby
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

logger = logging.getLogger("logcore.baby_meds")

KEY = "baby_med_plans_v1"
MATCH_DAYS = 3  # a dose given up to 3 days early or late still ticks the planned one
LAST_HOUR = 21  # no reminder after 9 PM local
FOLLOWUP_MINUTES = 30  # one gentle follow-up if the push got no answer, then no more
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _now(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _plans() -> list[dict]:
    return user_kv.get(FAMILY_STORE, KEY, {"plans": []}).get("plans", [])


def _same(a: str, b: str) -> bool:
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    return bool(a and b) and (a == b or a in b or b in a)


def _local_day(iso: str, user: str) -> date:
    return datetime.fromisoformat(iso).astimezone(baby._tz(user)).date()


def _check_day(v, name="on") -> str:
    text = str(v or "").strip()
    if not _DAY.fullmatch(text):
        raise ValueError(f"{name} must be a date like 2027-01-01")
    date.fromisoformat(text)
    return text


# -- writing ----------------------------------------------------------------


def add_plan(user: dict, name: str, doses: list, hour: int = 9, minute: int = 0, note: str = "", now=None) -> dict:
    """Create a plan. doses = [{on, amount, done_record_id?}] (or [date, amount] pairs)."""
    baby._can_write(user)
    nm = (name or "").strip()
    if not nm:
        raise ValueError("A plan needs a medicine name")
    if not 0 <= int(hour) <= 23 or not 0 <= int(minute) <= 59:
        raise ValueError("hour must be 0-23 and minute 0-59")
    if not doses:
        raise ValueError("A plan needs at least one dose")
    built = []
    for d in doses:
        if isinstance(d, (list, tuple)):
            d = {"on": d[0], "amount": d[1] if len(d) > 1 else ""}
        rec = d.get("done_record_id")
        built.append({"id": uuid.uuid4().hex[:8], "on": _check_day(d.get("on")),
                      "amount": str(d.get("amount") or "").strip(),
                      "done_record_id": rec or None, "done_at": d.get("done_at") if rec else None,
                      "reminded_at": None})
    built.sort(key=lambda x: x["on"])
    plan = {"id": uuid.uuid4().hex[:10], "name": nm, "note": (note or "").strip(), "by": user["name"],
            "hour": int(hour), "minute": int(minute), "created_at": _iso(_now(now)), "hidden": False,
            "doses": built}
    existing = [p for p in _plans() if not p.get("hidden") and _same(p["name"], nm)
                and [x["on"] for x in p["doses"]] == [x["on"] for x in built]]
    if existing:  # loading the same plan twice must not double it
        return {**existing[0], "already_loaded": True}

    def mutate(cur):
        cur = cur or {"plans": []}
        cur["plans"].append(plan)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"plans": []})
    return plan


def load_file(user: dict, path: str, now=None) -> dict:
    """Load a plan from a JSON file ({name, hour, minute, note, doses:[...]})."""
    import json

    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return add_plan(user, data["name"], data["doses"], data.get("hour", 9), data.get("minute", 0), data.get("note", ""), now)


def set_hidden(user: dict, plan_id: str, hidden: bool = True) -> dict:
    baby._can_write(user)
    box: dict[str, Any] = {}

    def mutate(cur):
        for p in (cur or {"plans": []})["plans"]:
            if p["id"] == plan_id:
                p["hidden"] = bool(hidden)
                box["p"] = dict(p)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"plans": []})
    if "p" not in box:
        raise ValueError("No such plan")
    return box["p"]


# -- matching a logged dose ---------------------------------------------------


def _nearest(plans: list[dict], name: str, given: date) -> tuple[dict, dict] | None:
    best = None
    for p in plans:
        if p.get("hidden") or not _same(p["name"], name):
            continue
        for d in p["doses"]:
            if d.get("done_record_id"):
                continue
            gap = abs((date.fromisoformat(d["on"]) - given).days)
            if gap <= MATCH_DAYS and (best is None or (gap, d["on"]) < best[0]):
                best = ((gap, d["on"]), p, d)
    return (best[1], best[2]) if best else None


def tick(user_name: str, rec: dict) -> dict | None:
    """A medicine record was logged (or restored): tick the matching planned dose."""
    given = _local_day(rec["at"], user_name)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"plans": []}
        hit = _nearest(cur["plans"], rec.get("name", ""), given)
        if hit:
            p, d = hit
            d["done_record_id"], d["done_at"] = rec["id"], rec["at"]
            box["r"] = {"plan": p["name"], "dose_on": d["on"], "amount": d["amount"]}
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"plans": []})
    return box.get("r")


def untick(record_id: str) -> None:
    """The medicine record was hidden: its planned dose is open again."""

    def mutate(cur):
        for p in (cur or {"plans": []})["plans"]:
            for d in p["doses"]:
                if d.get("done_record_id") == record_id:
                    d["done_record_id"] = d["done_at"] = None
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"plans": []})


# -- reading ------------------------------------------------------------------


def dose_status(d: dict, today: date) -> str:
    if d.get("done_record_id"):
        return "done"
    if d.get("skipped_at"):
        return "skipped"  # the parent tapped Skip: not missed, not asked again
    on = date.fromisoformat(d["on"])
    return "due" if on == today else "upcoming" if on > today else "missed"


def _day_label(on: date, today: date) -> str:
    n = (on - today).days
    if n == 0:
        return "today"
    if n == 1:
        return "tomorrow"
    return on.strftime("%a") if 0 < n < 7 else on.strftime("%a %b %-d")


def _family_names() -> list[str]:
    try:
        from services import auth_service, family_scope

        return [u["name"] for u in auth_service.all_users() if not family_scope.is_guest(u)]
    except Exception:
        return []


def view(user_name: str = "", now=None) -> dict:
    """Plans with each dose done / due / upcoming / missed, and the one `next` line."""
    if not user_name:  # screens and tools pass the person; the family clock is the first account's
        user_name = _family_names()[0] if _family_names() else ""
    today = _now(now).astimezone(baby._tz(user_name)).date()
    out, nxt = [], None
    for p in _plans():
        if p.get("hidden"):
            continue
        doses = [{**d, "status": dose_status(d, today)} for d in p["doses"]]
        out.append({**p, "doses": doses,
                    "counts": {s: sum(1 for d in doses if d["status"] == s) for s in ("done", "due", "upcoming", "missed")}})
        for d in doses:
            if d["status"] in ("due", "upcoming", "missed"):
                key = (d["on"] < today.isoformat() and 1 or 0, d["on"])  # today/future first, then missed
                if nxt is None or key < nxt[0]:
                    nxt = (key, p, d)
    next_dose = None
    if nxt:
        _, p, d = nxt
        on = date.fromisoformat(d["on"])
        label = _day_label(on, today)
        next_dose = {"plan_id": p["id"], "name": p["name"], "amount": d["amount"], "on": d["on"],
                     "status": dose_status(d, today), "label": label,
                     "text": f"next: {p['name']}, {d['amount']}, {label}" if d["amount"] else f"next: {p['name']}, {label}"}
    return {"plans": out, "next": next_dose}


def respond(user: dict, plan_id: str, on: str, result: str, now=None) -> dict:
    """The Given / Skip buttons of the reminder push. Given logs the medicine (which ticks the dose);
    Skip marks that day's dose skipped (kept, shown as skipped, never asked again). Idempotent."""
    baby._can_write(user)
    if result not in ("given", "skip"):
        raise ValueError("result must be given or skip")
    plan = next((p for p in _plans() if p["id"] == plan_id), None)
    dose = next((d for d in (plan or {}).get("doses", []) if d["on"] == on), None)
    if not plan or not dose:
        raise ValueError("No such dose")
    if dose.get("done_record_id") or dose.get("skipped_at"):
        return {"ok": True, "state": "already_answered"}
    if result == "given":
        from module_packages.daily.backend import baby_health

        baby_health.log_medicine(user, plan["name"], dose=dose.get("amount") or "", now=now)
        return {"ok": True, "state": "given"}

    def mutate(cur):
        for p in (cur or {"plans": []})["plans"]:
            if p["id"] == plan_id:
                for d in p["doses"]:
                    if d["on"] == on and not d.get("done_record_id"):
                        d["skipped_at"] = _iso(_now(now))
                        d["skipped_by"] = user["name"]
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"plans": []})
    return {"ok": True, "state": "skipped"}


# -- reminders ----------------------------------------------------------------


def run_reminders(now=None, notify=None) -> int:
    """Push each due dose once to every non-guest account. Returns doses sent. Never raises."""
    try:
        from services import auth_service, family_scope

        t = _now(now)
        users = [u for u in auth_service.all_users() if not family_scope.is_guest(u)]
        if not users:
            return 0
        tz = baby._tz(users[0]["name"])  # the family shares one clock; the first account sets it
        local = t.astimezone(tz)
        today = local.date().isoformat()
        sending: list[tuple[str, dict, str, bool]] = []  # (name, dose, plan id, is_followup)

        def mutate(cur):
            for p in (cur or {"plans": []})["plans"]:
                if p.get("hidden"):
                    continue
                if (local.hour, local.minute) < (p.get("hour", 9), p.get("minute", 0)) or local.hour >= LAST_HOUR:
                    continue
                for d in p["doses"]:
                    if d["on"] != today or d.get("done_record_id") or d.get("skipped_at"):
                        continue
                    if not d.get("reminded_at"):
                        d["reminded_at"] = _iso(t)
                        sending.append((p["name"], dict(d), p["id"], False))
                    elif not d.get("followup_at") and t - datetime.fromisoformat(d["reminded_at"]) >= timedelta(minutes=FOLLOWUP_MINUTES):
                        d["followup_at"] = _iso(t)
                        sending.append((p["name"], dict(d), p["id"], True))
            return cur

        user_kv.update(FAMILY_STORE, KEY, mutate, {"plans": []})
        if notify is None:
            from services.suggestions_service import notify_user as notify
        for name, d, plan_id, follow in sending:
            body = f"{d['amount']} today" if d["amount"] else "due today"
            if follow:
                body = f"Still waiting: {body}. Last reminder."
            post = f"/api/v1/daily/baby/medicine-plans/{plan_id}/dose"
            actions = [
                {"action": "given", "title": "Given", "post": post, "body": {"on": d["on"], "result": "given"}},
                {"action": "skip", "title": "Skip today", "post": post, "body": {"on": d["on"], "result": "skip"}},
            ]
            for u in users:
                try:
                    notify(u["name"], f"💊 Baby's {name}", body, source="baby_medicine", url="/", push_actions=actions, tag=f"med-{plan_id}-{d['on']}")
                except Exception:
                    logger.exception("medicine reminder to %s failed", u["name"])
        return len(sending)
    except Exception:
        logger.exception("baby medicine reminders failed")
        return 0
