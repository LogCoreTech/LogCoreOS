"""Dose plans and 'next due' for a grown-up's medicines (the grown-up twin of baby_meds).

A DOSE is a health record of type "dose" (member_health.log_dose): medicine, amount, time taken. A PLAN says when
the next one is due, either at set clock times ("08:00", "20:00") or every N hours after the last dose. Plans live in
the record owner's own store (`member_med_plans_v1`), so they are as private as the rest of the health record and
follow the same access rule (member_health: owner, or the spouse while the owner's switch is on). Nothing is deleted
(a plan is hidden and can be restored; hiding a dose frees it, because 'next due' only counts doses that are not hidden).

`run_reminders()` (scheduler, every 15 min) pushes each due dose once to the PERSON it is for, never to anyone else,
and never after 9 PM local. Plain facts only; no medical advice."""

import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from module_packages.daily.backend import baby, member_health
from module_packages.daily.backend.baby_medical import _s
from services.store import user_kv

logger = logging.getLogger("logcore.member_meds")

KEY = "member_med_plans_v1"
LAST_HOUR = 21
SLOT_BEFORE = timedelta(hours=2)   # a dose taken up to 2 h early counts for a set time
SLOT_AFTER = timedelta(hours=6)    # ...and up to 6 h late; after that the slot is missed
_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _now(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _plans(owner: str) -> list[dict]:
    return (user_kv.get(owner, KEY, {"plans": []}) or {"plans": []}).get("plans", [])


def _same(a, b) -> bool:
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    return bool(a and b) and (a == b or a in b or b in a)


def _owner(viewer, member) -> str:
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The baby's medicines have their own plans (add_baby_medicine_plan).")
    return owner


def add_plan(viewer: dict, member=None, name="", amount="", times=None, every_hours=None, start_on="", end_on="",
             note="", now=None) -> dict:
    """times = ["08:00","20:00"] (the person's local clock) OR every_hours = 8 (after the last dose)."""
    owner = _owner(viewer, member)
    member_health._need_add(viewer, owner)
    nm = _s(name, 200)
    if not nm:
        raise ValueError("A plan needs a medicine name")
    clean_times: list[str] = []
    for t in times or []:
        m = _TIME.fullmatch(str(t).strip())
        if not m:
            raise ValueError("times must look like 08:00")
        clean_times.append(f"{int(m.group(1)):02d}:{m.group(2)}")
    clean_times = sorted(set(clean_times))
    hours = None
    if every_hours not in (None, ""):
        hours = float(every_hours)
        if not 0.5 <= hours <= 24 * 14:
            raise ValueError("every_hours looks wrong")
    if bool(clean_times) == (hours is not None):
        raise ValueError("Give either set times (like 08:00 and 20:00) or 'every N hours', not both and not neither")
    for k, v in (("start_on", start_on), ("end_on", end_on)):
        if v and not _DAY.fullmatch(str(v)):
            raise ValueError(f"{k} must be a date like 2027-01-01")
        if v:
            date.fromisoformat(str(v))
    plan: dict[str, Any] = {"id": uuid.uuid4().hex[:10], "name": nm, "amount": _s(amount, 100), "times": clean_times,
                            "every_hours": hours, "start_on": str(start_on or ""), "end_on": str(end_on or ""),
                            "note": _s(note), "by": viewer["name"], "created_at": _iso(_now(now)), "hidden": False,
                            "reminded_for": None}
    stamp = member_health.stamp_for(viewer, owner)
    if stamp:
        plan["added_by"] = stamp
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"plans": []}
        for p in cur["plans"]:  # the same plan twice must not double
            if not p.get("hidden") and _same(p["name"], nm) and p["times"] == clean_times and p["every_hours"] == hours:
                box["dup"] = dict(p)
                return cur
        cur["plans"].append(plan)
        return cur

    user_kv.update(owner, KEY, mutate, {"plans": []})
    return {**box["dup"], "already_loaded": True} if "dup" in box else plan


def set_plan_hidden(viewer: dict, member, plan_id: str, hidden: bool = True) -> dict:
    owner = _owner(viewer, member)
    member_health._need_write(viewer, owner)
    box: dict[str, Any] = {}

    def mutate(cur):
        for p in (cur or {"plans": []})["plans"]:
            if p["id"] == plan_id:
                p["hidden"] = bool(hidden)
                box["p"] = dict(p)
        return cur

    user_kv.update(owner, KEY, mutate, {"plans": []})
    if "p" not in box:
        raise ValueError("No such plan")
    return box["p"]


# -- next due --------------------------------------------------------------------------------------------


def _doses(owner: str) -> list[dict]:
    rows = [r for r in member_health._load(owner) if r.get("type") == "dose" and not r.get("hidden")]
    rows.sort(key=lambda r: r.get("at", ""), reverse=True)
    return rows


def _at(r) -> datetime:
    return datetime.fromisoformat(r["at"]).astimezone(timezone.utc)


def next_due(plan: dict, doses: list[dict], owner: str, now: datetime) -> dict | None:
    """{'due_at': iso, 'status': 'overdue'|'due'|'upcoming'} or None when the plan has ended."""
    tz = baby._tz(owner)
    local = now.astimezone(tz)
    mine = [d for d in doses if _same(d.get("name"), plan["name"])]
    start = date.fromisoformat(plan["start_on"]) if plan.get("start_on") else None
    end = date.fromisoformat(plan["end_on"]) if plan.get("end_on") else None
    if end and local.date() > end:
        return None
    if plan.get("every_hours"):
        gap = timedelta(hours=plan["every_hours"])
        due = _at(mine[0]) + gap if mine else max(now, datetime.fromisoformat(plan["created_at"]))
        if start and due.astimezone(tz).date() < start:
            due = datetime.combine(start, datetime.min.time(), tz).astimezone(timezone.utc)
    else:
        due = None
        day = max(local.date() - timedelta(days=1), start) if start else local.date() - timedelta(days=1)
        for _ in range(4):
            for t in plan["times"]:
                hh, mm = int(t[:2]), int(t[3:])
                slot = datetime.combine(day, datetime.min.time().replace(hour=hh, minute=mm), tz).astimezone(timezone.utc)
                if slot < now - SLOT_AFTER:
                    continue  # too old: missed, not 'due' any more
                if any(slot - SLOT_BEFORE <= _at(d) <= slot + SLOT_AFTER for d in mine):
                    continue  # taken
                due = slot
                break
            if due:
                break
            day += timedelta(days=1)
        if due is None:
            return None
    if end and due.astimezone(tz).date() > end:
        return None
    status = "upcoming" if due > now else ("due" if now - due < timedelta(hours=1) else "overdue")
    return {"due_at": _iso(due), "status": status}


def view(viewer: dict, member=None, now=None) -> dict:
    """The medicine view: plans with next due, the recent doses, and the one 'next' line."""
    owner = _owner(viewer, member)
    member_health._need_read(viewer, owner)
    t = _now(now)
    doses = _doses(owner)
    out, nxt = [], None
    for p in _plans(owner):
        if p.get("hidden"):
            continue
        nd = next_due(p, doses, owner, t)
        last = next((d for d in doses if _same(d.get("name"), p["name"])), None)
        out.append({**p, "next_due": nd, "last_dose_at": last["at"] if last else None})
        if nd and (nxt is None or nd["due_at"] < nxt[0]["due_at"]):
            nxt = (nd, p)
    nxt_out = None
    if nxt:
        nd, p = nxt
        nxt_out = {"plan_id": p["id"], "name": p["name"], "amount": p.get("amount", ""), **nd}
    recent = [{"id": d["id"], "name": d["name"], "dose": d.get("dose", ""), "at": d["at"],
               "added_by": d.get("added_by", "")} for d in doses[:50]]
    return {"member": owner, "plans": out, "next": nxt_out, "recent_doses": recent}


# -- reminders -------------------------------------------------------------------------------------------


def run_reminders(now=None, notify=None) -> int:
    """Push each due dose once, to the person it is for. Returns pushes sent. Never raises."""
    try:
        from services import auth_service, family_scope

        t = _now(now)
        users = [u for u in auth_service.all_users() if not family_scope.is_guest(u)]
        sent = 0
        if notify is None:
            from services.suggestions_service import notify_user as notify
        for u in users:
            owner = u["name"]
            if baby._tz(owner) is None or t.astimezone(baby._tz(owner)).hour >= LAST_HOUR:
                continue
            doses = _doses(owner)
            sending: list[tuple[str, dict]] = []

            def mutate(cur):
                for p in (cur or {"plans": []})["plans"]:
                    if p.get("hidden"):
                        continue
                    nd = next_due(p, doses, owner, t)
                    if nd and nd["status"] in ("due", "overdue") and p.get("reminded_for") != nd["due_at"]:
                        p["reminded_for"] = nd["due_at"]
                        sending.append((p["name"], dict(p)))
                return cur

            if not _plans(owner):
                continue
            user_kv.update(owner, KEY, mutate, {"plans": []})
            for name, p in sending:
                try:
                    notify(owner, f"💊 {name}", f"{p['amount']} due now" if p.get("amount") else "due now",
                           source="member_medicine", url="/")
                    sent += 1
                except Exception:
                    logger.exception("medicine reminder to %s failed", owner)
        return sent
    except Exception:
        logger.exception("member medicine reminders failed")
        return 0
