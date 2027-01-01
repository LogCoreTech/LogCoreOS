"""Body record: metrics (latest + trend per catalog item), exercise (exercises, workouts, sets) and the program.

Privacy is the grown-up health records' own: every read/write goes through member_health's checks (resolve, _need_read,
_need_add), so the rules are identical and nobody outside the allowed people reaches a record. Everything is local (user_kv).

Metric rows are the SAME records as the rest of the health timeline (member_health_v1, type "metric"), so they show in
the timeline, edit and hide like any other record. Shape: {metric, value, unit, source, range_low, range_high, note}.
source = "self-reported" (typed in) or "band" (the Apple Watch ingest; its raw readings stay in module health).
Plain facts only: outside the range -> "Outside the range. Ask your doctor." Never a diagnosis."""

import uuid
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from module_packages.daily.backend import baby, body_catalog, member_health, service
from module_packages.daily.backend.baby_medical import no_ssn, _s
from module_packages.daily.backend import retention
from services import auth_service
from services.store import user_kv

CUSTOM_KEY = "body_catalog_v1"
EX_KEY = "body_exercise_v1"
SOURCES = ("self-reported", "band")
ASK = "Outside the range. Ask your doctor."


# -- catalog ---------------------------------------------------------------------------------------


def _custom(owner: str) -> list[dict]:
    return (user_kv.get(owner, CUSTOM_KEY, {"items": []}) or {"items": []}).get("items", [])


def catalog(viewer: dict, member: str | None = None) -> dict:
    owner = member_health.resolve(viewer, member)
    member_health._need_read(viewer, owner)
    return {"groups": body_catalog.GROUPS, "items": list(body_catalog.CATALOG) + _custom(owner)}


def _entry(owner: str, key: str) -> dict:
    k = (key or "").strip().lower()
    if k in body_catalog.BY_KEY:
        return body_catalog.BY_KEY[k]
    for c in _custom(owner):
        if c["key"] == k:
            return c
    raise ValueError(f"Not in the catalog: {key!r}. Add it first (add_catalog_entry).")


def _num(v, name):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number")


def add_catalog_entry(viewer: dict, member: str | None = None, key: str = "", label: str = "", group: str = "Body",
                      unit: str = "", low=None, high=None) -> dict:
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups.")
    member_health._need_add(viewer, owner)
    label = _s(label, 80)
    if not label:
        raise ValueError("A catalog entry needs a label")
    k = "".join(ch if ch.isalnum() else "_" for ch in (key or label).strip().lower()).strip("_")[:40]
    if not k:
        raise ValueError("A catalog entry needs a key")
    if k in body_catalog.BY_KEY:
        raise ValueError(f"'{k}' is already in the catalog")
    if group not in body_catalog.GROUPS:
        group = "Body"
    lo, hi = _num(low, "low"), _num(high, "high")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("low can't be above high")
    entry = {"key": k, "label": label, "group": group, "unit": _s(unit, 20), "low": lo, "high": hi,
             "source": "self-reported", "custom": True}

    def mutate(cur):
        cur = cur or {"items": []}
        if any(c["key"] == k for c in cur["items"]):
            raise ValueError(f"'{k}' is already in the catalog")
        cur["items"].append(entry)
        return cur

    user_kv.update(owner, CUSTOM_KEY, mutate, {"items": []})
    return entry


# -- metrics ---------------------------------------------------------------------------------------


def _flag(value: float, low, high) -> bool:
    return (low is not None and value < low) or (high is not None and value > high)


def log_metric(viewer: dict, member: str | None = None, metric: str = "", value=None, at=None, note: str = "",
               unit: str = "", range_low=None, range_high=None, source: str = "self-reported", now=None) -> dict:
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups. For the baby use her own tools.")
    e = _entry(owner, metric)
    v = _num(value, "value")
    if v is None:
        raise ValueError("A metric needs a value (a number)")
    if not -1e6 < v < 1e9:
        raise ValueError("value looks wrong")
    if source not in SOURCES:
        raise ValueError("source must be one of " + ", ".join(SOURCES))
    lo, hi = _num(range_low, "range_low"), _num(range_high, "range_high")
    note = _s(note)
    no_ssn(note)
    fields = {"metric": e["key"], "label": e["label"], "group": e["group"], "value": v, "unit": _s(unit, 20) or e["unit"],
              "source": source, "range_low": lo, "range_high": hi, "note": note,
              "cat_low": e["low"], "cat_high": e["high"]}
    rec = member_health._add(viewer, owner, "metric", fields, now, at)
    return _public(rec)


def _range(r: dict) -> tuple:
    """The range printed with the result wins; else the catalog's typical range."""
    if r.get("range_low") is not None or r.get("range_high") is not None:
        return r.get("range_low"), r.get("range_high"), "printed"
    if r.get("cat_low") is not None or r.get("cat_high") is not None:
        return r.get("cat_low"), r.get("cat_high"), "typical"
    e = body_catalog.BY_KEY.get(r["metric"])
    if e and (e["low"] is not None or e["high"] is not None):
        return e["low"], e["high"], "typical"
    return None, None, ""


def _public(r: dict) -> dict:
    lo, hi, kind = _range(r)
    out = {"id": r["id"], "metric": r["metric"], "label": r.get("label", r["metric"]), "group": r.get("group", "Body"),
           "value": r["value"], "unit": r.get("unit", ""), "at": r.get("at", ""), "source": r.get("source", "self-reported"),
           "range_low": lo, "range_high": hi, "range_kind": kind, "note": r.get("note", ""),
           "flag": _flag(r["value"], lo, hi), "by": r.get("by", ""), "added_by": r.get("added_by", "")}
    out["ask_doctor"] = ASK if out["flag"] else ""
    return out


def get_metrics(viewer: dict, member: str | None = None, metric: str | None = None, group: str | None = None,
                limit: int = 60, full: bool = False) -> dict:
    """Latest value per metric, grouped, with a trend (oldest to newest, last `limit` points) per metric.
    full=True keeps every point (the CSV export)."""
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups.")
    member_health._need_read(viewer, owner)
    recs = [r for r in member_health._load(owner) if r["type"] == "metric" and not r.get("hidden")]
    if metric:
        recs = [r for r in recs if r["metric"] == metric.strip().lower()]
    recs.sort(key=lambda r: r.get("at", ""))
    by: dict[str, list] = {}
    for r in recs:
        by.setdefault(r["metric"], []).append(r)
    limit = max(1, min(int(limit or 60), 500))
    items = []
    for rows in by.values():
        pub = _public(rows[-1])
        if group and pub["group"] != group:
            continue
        pub["trend"] = [{"at": x.get("at", ""), "value": x["value"], "unit": x.get("unit", ""),
                         "source": x.get("source", "self-reported")}
                        for x in (rows if full else rows[-limit:])]
        pub["count"] = len(rows)
        pub["change"] = round(rows[-1]["value"] - rows[-2]["value"], 4) if len(rows) > 1 else None
        items.append(pub)
    order = {g: i for i, g in enumerate(body_catalog.GROUPS)}
    items.sort(key=lambda x: (order.get(x["group"], 99), x["label"]))
    groups = []
    for g in body_catalog.GROUPS:
        gi = [x for x in items if x["group"] == g]
        if gi:
            groups.append({"group": g, "items": gi})
    return {"member": owner, "groups": groups, "flagged": sum(1 for x in items if x["flag"]), "total": len(items),
            "note": "Self-reported plain facts. Not a diagnosis. Outside a range means ask your doctor."}


# -- exercise --------------------------------------------------------------------------------------

# His program (ALTAIR library/baileys/people/anthony/calisthenics-plan.md, made 2026-12-31). Skill ids = library
# calisthenics skills.md. Rough starting numbers, adjust by feel. Jump rope is on the weekend day.
PROGRAM = {
    "name": "Anthony's calisthenics plan",
    "owner": "anthony",  # first name; shown on this person's record only
    "rules": ["8-15 reps, last rep hard, 3 sets. Add reps, then a plate, then the harder skill.", "Rest 60-90 s.",
              "Stop on sharp or joint pain. Short sleep day: do only the first 2 moves."],
    "days": {
        "A": {"title": "Push + pull", "when": "Mon, Wed, Fri", "items": [
            {"exercise": "Parallette push-up, deep", "skill": "P4", "sets": 3, "reps": "15"},
            {"exercise": "One-arm dumbbell row 25 lb", "sets": 3, "reps": "12-15 per side"},
            {"exercise": "Pike push-up on parallettes", "skill": "P9", "sets": 3, "reps": "8-12"},
            {"exercise": "Reverse fly + curl superset", "sets": 3, "reps": "12-15"},
            {"exercise": "Parallette L-sit tuck hold", "skill": "C5", "sets": 3, "secs": 15}]},
        "B": {"title": "Legs + core", "when": "Tue, Thu", "items": [
            {"exercise": "Bulgarian split squat with dumbbells", "skill": "G3", "sets": 3, "reps": "10-12 per side"},
            {"exercise": "Single-leg bridge or dumbbell Romanian deadlift", "skill": "G10", "sets": 3, "reps": "12-15"},
            {"exercise": "Single-leg calf raise", "skill": "G11", "sets": 3, "reps": "15-20"},
            {"exercise": "Hollow body hold", "skill": "L1", "sets": 3, "secs": 30},
            {"exercise": "Side plank", "skill": "C2", "sets": 3, "secs": 40},
            {"exercise": "Grip trainer", "sets": 2, "reps": "to hard"}]},
        "W": {"title": "Health + skills", "when": "Sat, Sun", "items": [
            {"exercise": "Jump rope", "sets": 10, "secs": 60, "note": "10 minutes, 1 min on, 30 s off"},
            {"exercise": "Handstand practice, wall plank to chest-to-wall", "skill": "H1", "sets": 5, "secs": 25},
            {"exercise": "Tuck planche lean on parallettes", "skill": "P7", "sets": 5, "secs": 10},
            {"exercise": "Walk with Elora", "sets": 1, "note": "counts as the rest"}]},
    },
    "week": {"0": "A", "1": "B", "2": "A", "3": "B", "4": "A", "5": "W", "6": "W"},
    "gaps": "No pull-up bar or rings: the pull branch, levers and hanging core wait. Dips need a station.",
}


def _ex(owner: str) -> dict:
    d = user_kv.get(owner, EX_KEY, None) or {}
    d.setdefault("exercises", [])
    d.setdefault("workouts", [])
    return d


def _local_date(dt: datetime, user: str):
    return dt.astimezone(ZoneInfo(auth_service.get_user_timezone(user))).date()


def get_program(viewer: dict, member: str | None = None, day: str | None = None) -> dict:
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups.")
    member_health._need_read(viewer, owner)
    if (owner.split() or [""])[0].lower() != PROGRAM["owner"]:
        return {"name": "", "rules": [], "days": {}, "week": {}, "gaps": "", "today": None}
    d = _local_date(baby._parse(day, owner, "day"), owner) if day else auth_service.today_for_user(owner)
    letter = PROGRAM["week"][str(d.weekday())]
    return {**PROGRAM, "today": {"letter": letter, **PROGRAM["days"][letter]}}


def _ex_id(name: str, d: dict) -> str:
    name = _s(name, 80)
    if not name:
        raise ValueError("An exercise needs a name")
    for e in d["exercises"]:
        if e["name"].lower() == name.lower():
            return e["id"]
    e = {"id": uuid.uuid4().hex[:8], "name": name}
    d["exercises"].append(e)
    return e["id"]


def _clean_set(s: dict) -> dict:
    if not isinstance(s, dict):
        raise ValueError("Each set is an object: exercise, reps, weight, secs, rpe")
    out: dict[str, Any] = {"exercise": _s(s.get("exercise"), 80)}
    if not out["exercise"]:
        raise ValueError("Each set needs an exercise name")
    for k, lo, hi in (("reps", 0, 2000), ("weight", 0, 2000), ("secs", 0, 86400), ("rpe", 1, 10)):
        v = _num(s.get(k), k)
        if v is not None:
            if not lo <= v <= hi:
                raise ValueError(f"{k} looks wrong")
            out[k] = v
    if len(out) == 1:
        raise ValueError("A set needs reps, weight, secs or rpe")
    return out


def log_workout(viewer: dict, member: str | None = None, name: str = "", sets: list | None = None, at=None,
                finish: bool = True, note: str = "", now=None) -> dict:
    """One workout with its sets. finish=True (default) ticks the 'Workout' chain item (own record only)."""
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups.")
    member_health._need_add(viewer, owner)
    clean = [_clean_set(s) for s in (sets or [])]
    if not clean:
        raise ValueError("A workout needs at least one set")
    t = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    when = baby._parse(at, viewer["name"], "at").astimezone(timezone.utc).replace(microsecond=0) if at else t
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {}
        cur.setdefault("exercises", [])
        cur.setdefault("workouts", [])
        for s in clean:
            s["exercise_id"] = _ex_id(s["exercise"], cur)
        w = {"id": uuid.uuid4().hex[:10], "name": _s(name, 80) or "Workout", "at": when.isoformat(), "sets": clean,
             "note": _s(note), "finished": bool(finish), "by": viewer["name"], "created_at": t.isoformat(), "hidden": False}
        if member_health.stamp_for(viewer, owner):
            w["added_by"] = member_health.stamp_for(viewer, owner)
        cur["workouts"].append(w)
        box["w"] = w
        return cur

    user_kv.update(owner, EX_KEY, mutate, {"exercises": [], "workouts": []})
    w = dict(box["w"])
    w["chain_ticked"] = False
    if finish and owner == viewer["name"]:
        try:
            service.check_off(owner, "Workout", _local_date(when, owner).isoformat() if at else None)
            w["chain_ticked"] = True
        except ValueError:
            pass  # no 'Workout' item in this person's chain, or a future day: the workout is saved anyway
    return w


def get_workouts(viewer: dict, member: str | None = None, limit: int = 30, include_hidden: bool = False) -> dict:
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups.")
    member_health._need_read(viewer, owner)
    d = _ex(owner)
    own = include_hidden and owner == viewer["name"]
    rows = [w for w in d["workouts"] if own or not w.get("hidden")]
    rows.sort(key=lambda w: w.get("at", ""), reverse=True)
    limit = max(1, min(int(limit or 30), 200))
    return {"member": owner, "workouts": rows[:limit], "total": len(rows), "exercises": d["exercises"]}


def set_workout_hidden(viewer: dict, workout_id: str, member: str | None = None, hidden: bool = True) -> dict:
    """Hide a wrong workout, or bring it back. Never deletes."""
    owner = member_health.resolve(viewer, member)
    if owner == member_health.BABY:
        raise ValueError("The body record is for grown-ups.")
    member_health._need_write(viewer, owner)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"exercises": [], "workouts": []}
        for w in cur.get("workouts", []):
            if w["id"] == workout_id:
                retention.stamp(w, hidden)
                box["w"] = dict(w)
        return cur

    user_kv.update(owner, EX_KEY, mutate, {"exercises": [], "workouts": []})
    if "w" not in box:
        raise ValueError("No such workout")
    return box["w"]
