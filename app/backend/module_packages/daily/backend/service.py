"""The Today screen's own data: the daily chain, the one "right now" focus,
the seven areas and the 2-minute list. One small JSON value per person in
`user_kv` (key "today_v1"): no schema change, nothing for a migration to do.

Every function takes the person's account name and an optional `today`
(a date) so tests never depend on the clock. Dates are ISO strings in the
person's own timezone (auth_service.today_for_user)."""

import uuid
from datetime import date, timedelta
from typing import Any

from services import auth_service
from services.store import user_kv

KEY = "today_v1"
DOT_DAYS = 14
WEEK_DAYS = 7
WARN_DAYS = 7  # "nothing in N days" shows once an area is this quiet

DEFAULT_CHAIN = [
    {"id": "workout", "label": "Workout", "time": None},
    {"id": "family-prayer", "label": "Family prayer", "time": "8 PM"},
]
DEFAULT_AREAS = ["Faith", "Husband", "Dad", "Body", "Mind", "LogCore", "Friends"]
DEFAULT_TWO_MIN = [
    "Pray one line with her",
    "Read one page",
    "Text one couple",
]


def _today(user: str, today: date | None) -> date:
    return today or auth_service.today_for_user(user)


def _d(value: Any, name: str = "date") -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError(f"{name} must be YYYY-MM-DD") from exc


def _slug(text: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in text.strip()).strip("-")
    return "-".join(p for p in out.split("-") if p) or uuid.uuid4().hex[:6]


def _fresh(today: date) -> dict:
    return {
        "baby_due": None,
        "chain_items": [dict(i, start=today.isoformat()) for i in DEFAULT_CHAIN],
        "chain": {},  # item id -> sorted list of done dates
        "focus": None,  # {title, note, set_on, done_on}
        "areas": list(DEFAULT_AREAS),
        "touches": {},  # area name -> [{date, note}]
        "two_min": [{"id": uuid.uuid4().hex[:8], "text": t} for t in DEFAULT_TWO_MIN],
    }


def load(user: str, today: date | None = None) -> dict:
    state = user_kv.get(user, KEY, None)
    if state is None:
        state = _fresh(_today(user, today))
        user_kv.set(user, KEY, state)
    return state


def _mutate(user: str, today: date | None, fn):
    base = _today(user, today)

    # user_kv.update stores what mutate returns, so keep the state as the value
    box = {}

    def mutate(current):
        state = current if current is not None else _fresh(base)
        box["result"] = fn(state)
        return state

    user_kv.update(user, KEY, mutate)
    return box["result"]


# -- settings ------------------------------------------------------------------


def get_settings(user: str, today: date | None = None) -> dict:
    s = load(user, today)
    return {
        "baby_due": s.get("baby_due"),
        "chain_items": [
            {"id": i["id"], "label": i["label"], "time": i.get("time")} for i in s["chain_items"]
        ],
        "areas": s["areas"],
    }


def set_settings(
    user: str,
    baby_due: str | None = None,
    clear_baby_due: bool = False,
    chain_items: list | None = None,
    areas: list | None = None,
    today: date | None = None,
) -> dict:
    base = _today(user, today)

    def fn(s):
        if clear_baby_due:
            s["baby_due"] = None
        elif baby_due:
            s["baby_due"] = _d(baby_due, "baby_due").isoformat()
        if chain_items is not None:
            old = {i["id"]: i for i in s["chain_items"]}
            new = []
            for raw in chain_items:
                item = raw if isinstance(raw, dict) else {"label": str(raw)}
                label = str(item.get("label") or "").strip()
                if not label:
                    raise ValueError("Each chain item needs a label")
                iid = item.get("id") or _slug(label)
                keep = old.get(iid, {})
                new.append(
                    {
                        "id": iid,
                        "label": label,
                        "time": item.get("time", keep.get("time")),
                        "start": keep.get("start") or base.isoformat(),
                    }
                )
            if not new:
                raise ValueError("The chain needs at least one item")
            s["chain_items"] = new  # history of removed items stays in s["chain"]
        if areas is not None:
            names = [str(a).strip() for a in areas if str(a).strip()]
            if not names:
                raise ValueError("Give at least one area")
            s["areas"] = names  # touches of removed areas stay stored

    _mutate(user, today, fn)
    return get_settings(user, today)


# -- the chain -----------------------------------------------------------------


def streak_for(done: set[str], start: date, today: date) -> dict:
    """Never two days in a row missed. Walk from the item's start day to today:
    a done day adds 1; the first miss is forgiven; a second miss in a row
    resets the streak to 0. Today still pending neither adds nor breaks.
    `at_risk` = yesterday was missed, so today must be done."""
    streak = 0
    prev_missed = False
    day = start
    while day < today:
        if day.isoformat() in done:
            streak += 1
            prev_missed = False
        else:
            if prev_missed:
                streak = 0
            prev_missed = True
        day += timedelta(days=1)
    today_done = today.isoformat() in done
    if today >= start:
        if today_done:
            streak += 1
            prev_missed = False
    return {
        "streak": streak,
        "today_done": today_done,
        "at_risk": prev_missed and not today_done and today > start,
    }


def _dots(done: set[str], start: date, today: date, days: int) -> list[dict]:
    out = []
    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        iso = day.isoformat()
        if iso in done:
            status = "yes"
        elif day == today:
            status = "today"
        elif day < start:
            status = "none"
        else:
            status = "missed"
        out.append({"date": iso, "status": status})
    return out


def list_chain(user: str, today: date | None = None) -> dict:
    t = _today(user, today)
    s = load(user, t)
    items = []
    for item in s["chain_items"]:
        done = set(s["chain"].get(item["id"], []))
        start = _d(item.get("start") or t.isoformat())
        info = streak_for(done, start, t)
        items.append(
            {
                "id": item["id"],
                "label": item["label"],
                "time": item.get("time"),
                **info,
                "dots": _dots(done, start, t, DOT_DAYS),
            }
        )
    return {"date": t.isoformat(), "rule": "Never two days in a row missed", "items": items}


def _find_item(s: dict, item: str) -> dict:
    key = str(item or "").strip().lower()
    for i in s["chain_items"]:
        if key in (i["id"].lower(), i["label"].lower()):
            return i
    raise ValueError(
        f"No chain item {item!r}. Items: " + ", ".join(i["label"] for i in s["chain_items"])
    )


def check_off(user: str, item: str, day: str | None = None, today: date | None = None) -> dict:
    t = _today(user, today)
    when = _d(day) if day else t
    if when > t:
        raise ValueError("Can't check off a day that hasn't happened yet")

    def fn(s):
        it = _find_item(s, item)
        days = set(s["chain"].get(it["id"], []))
        days.add(when.isoformat())
        s["chain"][it["id"]] = sorted(days)
        if when < _d(it.get("start") or t.isoformat()):
            it["start"] = when.isoformat()  # back-filling moves the start earlier

    _mutate(user, today, fn)
    return list_chain(user, t)


def uncheck(user: str, item: str, day: str | None = None, today: date | None = None) -> dict:
    t = _today(user, today)
    when = _d(day) if day else t

    def fn(s):
        it = _find_item(s, item)
        s["chain"][it["id"]] = [d for d in s["chain"].get(it["id"], []) if d != when.isoformat()]

    _mutate(user, today, fn)
    return list_chain(user, t)


# -- right now (focus) -----------------------------------------------------------


def get_focus(user: str, today: date | None = None) -> dict:
    t = _today(user, today)
    f = load(user, t).get("focus")
    if not f or f.get("done_on"):
        return {"focus": None, "last_done": f if f else None}
    return {"focus": f, "last_done": None}


def set_focus(user: str, title: str, note: str = "", today: date | None = None) -> dict:
    title = str(title or "").strip()
    if not title:
        raise ValueError("A focus needs a title")
    t = _today(user, today)

    def fn(s):
        s["focus"] = {
            "title": title[:120],
            "note": str(note or "").strip()[:300],
            "set_on": t.isoformat(),
            "done_on": None,
        }

    _mutate(user, today, fn)
    return get_focus(user, today)


def complete_focus(user: str, today: date | None = None) -> dict:
    t = _today(user, today)

    def fn(s):
        f = s.get("focus")
        if not f or f.get("done_on"):
            raise ValueError("There is no open focus to finish")
        f["done_on"] = t.isoformat()
        # Finishing a focus that matches a chain item checks that item off today.
        low = f["title"].strip().lower()
        for it in s["chain_items"]:
            if low in (it["id"].lower(), it["label"].lower()):
                days = set(s["chain"].get(it["id"], []))
                days.add(t.isoformat())
                s["chain"][it["id"]] = sorted(days)

    _mutate(user, today, fn)
    return get_focus(user, today)


# -- the seven areas -------------------------------------------------------------


def _open_counts(user: str, areas: list[str]) -> dict[str, int]:
    from services import task_service

    counts = {a: 0 for a in areas}
    low = {a.lower(): a for a in areas}
    for task in task_service.list_tasks(user):
        if task.get("status") != "pending":
            continue
        names = [str(task.get("category") or "").lower()] + [
            str(x).lower() for x in task.get("tags") or []
        ]
        for n in {n for n in names if n in low}:
            counts[low[n]] += 1
    return counts


def list_areas(user: str, today: date | None = None) -> dict:
    t = _today(user, today)
    s = load(user, t)
    counts = _open_counts(user, s["areas"])
    out = []
    for name in s["areas"]:
        touches = sorted(s["touches"].get(name, []), key=lambda x: x["date"])
        last = touches[-1] if touches else None
        days_since = (t - _d(last["date"])).days if last else None
        touched = {x["date"] for x in touches}
        week = []
        for back in range(WEEK_DAYS - 1, -1, -1):
            day = t - timedelta(days=back)
            status = "yes" if day.isoformat() in touched else ("today" if day == t else "no")
            week.append({"date": day.isoformat(), "status": status})
        out.append(
            {
                "area": name,
                "last_touched": last["date"] if last else None,
                "last_note": last.get("note") if last else None,
                "days_since": days_since,
                "open": counts.get(name, 0),
                "week": week,
                "warning": (
                    "nothing yet"
                    if last is None
                    else f"nothing in {days_since} days"
                    if days_since >= WARN_DAYS
                    else None
                ),
            }
        )
    return {"date": t.isoformat(), "warn_after_days": WARN_DAYS, "areas": out}


def touch_area(
    user: str, area: str, note: str = "", day: str | None = None, today: date | None = None
) -> dict:
    t = _today(user, today)
    when = _d(day) if day else t
    if when > t:
        raise ValueError("Can't log a day that hasn't happened yet")

    def fn(s):
        key = str(area or "").strip().lower()
        name = next((a for a in s["areas"] if a.lower() == key), None)
        if name is None:
            raise ValueError(f"No area {area!r}. Areas: " + ", ".join(s["areas"]))
        s["touches"].setdefault(name, []).append(
            {"date": when.isoformat(), "note": str(note or "").strip()[:200]}
        )

    _mutate(user, today, fn)
    return list_areas(user, t)


# -- the 2-minute list ---------------------------------------------------------


def list_two_min(user: str) -> list[dict]:
    seen, out = set(), []
    for it in load(user)["two_min"]:
        key = " ".join(str(it.get("text", "")).lower().split())
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def add_two_min(user: str, text: str) -> list[dict]:
    text = str(text or "").strip()
    if not text:
        raise ValueError("Write the quick action")

    def fn(s):
        if any(" ".join(i["text"].lower().split()) == " ".join(text.lower().split()) for i in s["two_min"]):
            return
        s["two_min"].append({"id": uuid.uuid4().hex[:8], "text": text[:120]})

    _mutate(user, None, fn)
    return list_two_min(user)


def remove_two_min(user: str, item_id: str) -> list[dict]:
    def fn(s):
        key = str(item_id or "").strip().lower()
        keep = [i for i in s["two_min"] if i["id"] != item_id and i["text"].lower() != key]
        if len(keep) == len(s["two_min"]):
            raise ValueError(f"No 2-minute action {item_id!r}")
        s["two_min"] = keep

    _mutate(user, None, fn)
    return list_two_min(user)


# -- the whole screen ----------------------------------------------------------


def days_to_baby(due: str | None, today: date) -> int | None:
    return (_d(due) - today).days if due else None


def get_today(user: str, today: date | None = None) -> dict:
    t = _today(user, today)
    s = load(user, t)
    from services import priority_service

    top3 = [
        {"id": x["id"], "title": x["title"], "due_date": x.get("due_date"), "category": x.get("category")}
        for x in priority_service.get_top3(user)
    ]
    return {
        "date": t.isoformat(),
        "weekday": t.strftime("%A"),
        "baby_due": s.get("baby_due"),
        "days_to_baby": days_to_baby(s.get("baby_due"), t),
        **get_focus(user, t),
        "chain": list_chain(user, t)["items"],
        "next3": top3,
        "areas": list_areas(user, t)["areas"],
        "two_min": list_two_min(user),
    }
