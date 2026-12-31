"""The baby log: feeds, sleep, diapers and notes, shared by the whole family.

One JSON value in `user_kv` under the family store (`_household`, key
"baby_log_v1"), so every family member sees the same log and nobody outside
this household can (a different instance has its own database). Nothing is
deleted at once: "removing" an entry hides it (`hidden: true`, `hidden_at`) and it
can be restored; 30 days after hiding it is deleted for good (retention.py). Each entry records who logged it (`by`).

Times are stored as UTC ISO strings ("2026-12-25T09:10:00+00:00") and shown in
the viewer's own timezone. Every function takes `now` (a UTC datetime) so
tests never depend on the clock."""

import hashlib
import re
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from module_packages.daily.backend import retention
from services import auth_service, family_scope
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "baby_log_v1"
IMPORT_KEY = "baby_log_import_v1"
NOTE_PATH = "Family/Baby Log"
KINDS = ("feed", "sleep", "diaper", "note", "pump", "tummy")
MILKS = ("breastmilk", "formula")
PUMP_SIDES = ("L", "R", "both")
SIDES = ("breast", "L", "R", "bottle")  # new feeds are breast / bottle; L and R only exist on old entries
DIAPERS = ("wet", "dirty", "both")
GAP_FEEDS = 8  # the last N feeds feed the "average gap" shown beside the next feed (info only)
DEFAULT_DAY_INTERVAL_H = 3.0  # baby profile `day_interval_h` (2-6, 0.5 steps)
DEFAULT_NIGHT_INTERVAL_H = 4.5  # baby profile `night_interval_h` (2-6, 0.5 steps)
DEFAULT_NIGHT_START = "22:00"  # baby profile `night_start` / `night_end` (HH:MM, family local time)
DEFAULT_NIGHT_END = "07:00"
BREAST_OUTCOMES = ("well", "little", "none")  # fed well / fed a little / didn't latch
BOTTLE_OUTCOMES = ("finished", "left_some", "refused")
LONG_FEED_MINUTES = 60  # the card asks "Still feeding?" after this
DEFAULT_TIMER_LIMIT = 45  # a feed timer left running stops itself after this many minutes (baby profile `feed_timer_limit`)
TAGS = ("sleepy", "took_poorly", "spit_up", "good_feed")  # one-tap notes on a feed
ML_PER_OZ = 29.5735


def is_feed(e: dict) -> bool:
    """THE counting rule. A feed counts in totals, the rolling 24 h counts, 'last fed' and the
    next-feed estimate. An attempt (didn't latch / refused the bottle) is kept and shown in the
    log but is not a feed. Old entries have no `attempt` field, so they are all feeds."""
    return e.get("kind") == "feed" and not e.get("attempt")


def _hours(v: Any, default: float) -> float:
    try:
        h = float(v)
    except (TypeError, ValueError):
        return default
    return h if 2 <= h <= 6 else default


def _hhmm(v: Any, default: str) -> time:
    try:
        hh, mm = str(v).split(":")
        return time(int(hh), int(mm))
    except (TypeError, ValueError):
        hh, mm = default.split(":")
        return time(int(hh), int(mm))


def feed_settings() -> dict:
    """Feed-interval settings (baby profile, read fresh each time so a change takes effect at once)."""
    from module_packages.daily.backend import baby_profile  # late: baby_profile -> baby_medical -> baby

    p = baby_profile.get()
    day = _hours(p.get("day_interval_h", p.get("feed_interval_hours")), DEFAULT_DAY_INTERVAL_H)  # old key = the day value
    return {
        "day_interval_h": day,
        "night_interval_h": _hours(p.get("night_interval_h"), DEFAULT_NIGHT_INTERVAL_H),
        "night_start": _hhmm(p.get("night_start"), DEFAULT_NIGHT_START).strftime("%H:%M"),
        "night_end": _hhmm(p.get("night_end"), DEFAULT_NIGHT_END).strftime("%H:%M"),
    }


def _is_night(local: datetime, cfg: dict) -> bool:
    start, end, tt = _hhmm(cfg["night_start"], DEFAULT_NIGHT_START), _hhmm(cfg["night_end"], DEFAULT_NIGHT_END), local.time()
    if start == end:
        return False
    return start <= tt or tt < end if start > end else start <= tt < end


def next_feed_at(last: datetime, tz: ZoneInfo, cfg: dict) -> tuple[datetime, int]:
    """Last feed (any type) + the interval for the time of day of that feed. A night result that lands in
    the day window is capped at the later of day start and last feed + the day interval. Returns (time, minutes)."""
    ll = last.astimezone(tz)
    if not _is_night(ll, cfg):
        m = round(cfg["day_interval_h"] * 60)
        return last + timedelta(minutes=m), m
    m = round(cfg["night_interval_h"] * 60)
    nxt = last + timedelta(minutes=m)
    if not _is_night(nxt.astimezone(tz), cfg):
        end = _hhmm(cfg["night_end"], DEFAULT_NIGHT_END)
        day_start = datetime.combine(ll.date(), end, tzinfo=tz)
        if day_start < ll:
            day_start += timedelta(days=1)
        cap = max(day_start.astimezone(timezone.utc), last + timedelta(minutes=round(cfg["day_interval_h"] * 60)))
        if cap < nxt:
            nxt = cap
    return nxt, round((nxt - last).total_seconds() / 60)


def counted_feeds(rows: list[dict]) -> list[dict]:
    return [e for e in rows if is_feed(e)]


def _utc(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _tz(user: str) -> ZoneInfo:
    try:
        return ZoneInfo(auth_service.get_user_timezone(user))
    except Exception:
        return ZoneInfo("UTC")


def _parse(value: Any, user: str, name: str = "time", now: datetime | None = None, past: bool = False) -> datetime:
    """An ISO string. With no offset it is read in the person's own timezone;
    a bare time like "03:10" means that time today (or yesterday if that is
    still in the future, so "fed at 11:50 PM" said at 12:10 AM is right). A full
    date-time with no offset that is still ahead and lands on today (the caller worked out
    "today" at 12:52 AM and sent 2026-12-31T23:23) means yesterday too. `past=True` (a thing
    that already happened: feeds, diapers, sleep) turns that on; other callers keep the time."""
    text = str(value).strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])?", text)
    tz = _tz(user)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if m.group(3):
            h = h % 12 + (12 if m.group(3).lower() == "pm" else 0)
        if h > 23 or mi > 59:
            raise ValueError(f"{name} must be a time like 3:10 AM or 2026-12-25T03:10")
        local_now = _utc(now).astimezone(tz)
        dt = datetime.combine(local_now.date(), time(h, mi), tzinfo=tz)
        if dt > local_now + timedelta(minutes=5):
            dt -= timedelta(days=1)
        return dt.astimezone(timezone.utc)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be a time like 3:10 AM or 2026-12-25T03:10") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
        local_now = _utc(now).astimezone(tz)
        if past and dt > local_now + timedelta(minutes=5) and dt.date() == local_now.date():
            dt -= timedelta(days=1)
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _load() -> list[dict]:
    return user_kv.get(FAMILY_STORE, KEY, {"entries": []}).get("entries", [])


def _can_write(user: dict) -> None:
    if family_scope.is_guest(user):
        from services import helper_sections

        if not (helper_sections.has(user, "baby_care") or helper_sections.health_ok(user, "baby")):
            raise ValueError("Guests can't add to the baby log.")


_SIDE_WORDS = {"left": "L", "l": "L", "right": "R", "r": "R", "breast": "breast", "bottle": "bottle", "b": "bottle"}


def _new_breast(side, sides, minutes):
    """A NEW feed has no left/right (owner 2026-12-30): L, R or sides given by an old caller become
    side 'breast' with the minutes added up. Old stored entries are never touched by this."""
    s = _SIDE_WORDS.get((side or "").strip().lower(), "")
    if s in ("L", "R") or (not s and sides):
        if sides:
            tot = 0.0
            for v in sides.values():
                tot += float(v)
            if minutes is None:
                minutes = round(tot, 1)
        return "breast", None, minutes
    return side, sides, minutes


def _amount_fields(oz_key: str, oz, ml) -> dict:
    """An amount, kept exactly as typed. `ml` given: the entry keeps the typed ml AND the same amount in oz
    (ml / 29.5735, unrounded) so every total still adds up; the unit it was entered in is remembered.
    Only `oz` given: just oz, as before (old rows look like this). Display converts, storage never rounds."""
    out: dict[str, Any] = {}
    ml_key = "ml" if oz_key == "oz" else "left_ml"
    if ml is not None:
        n = float(ml)
        if n < 0:
            raise ValueError(f"{ml_key} can't be negative")
        out[ml_key] = n
        out[oz_key] = n / ML_PER_OZ
        out["unit"] = "ml"
    elif oz is not None:
        n = float(oz)
        if n < 0:
            raise ValueError(f"{oz_key} can't be negative")
        out[oz_key] = n
        out.setdefault("unit", "oz")
    return out


def clean_tags(v: Any) -> list[str]:
    """One-tap feed tags: only the known ones, in a fixed order, no repeats."""
    if v is None or v == "":
        return []
    if isinstance(v, str):
        v = [v]
    want = {str(x).strip().lower().replace(" ", "_") for x in v}
    bad = want - set(TAGS)
    if bad:
        raise ValueError("tags can be: " + ", ".join(TAGS))
    return [x for x in TAGS if x in want]


def timer_limit() -> int:
    """Minutes after which a running feed timer stops itself (the baby profile, default 45)."""
    from module_packages.daily.backend import baby_profile  # late: baby_profile -> baby_medical -> baby

    try:
        n = int(float(baby_profile.get().get("feed_timer_limit") or DEFAULT_TIMER_LIMIT))
    except (TypeError, ValueError):
        n = DEFAULT_TIMER_LIMIT
    return n if n >= 5 else DEFAULT_TIMER_LIMIT


def _feed_fields(side, minutes=None, oz=None, milk=None, outcome=None, sides=None, left_oz=None, ml=None, left_ml=None) -> dict:
    """Validate and build the feed part of an entry. One place for every way a feed gets written
    (button, timer stop, 'earlier, about', Shortcut, MCP).

    side = breast / bottle (L / R only for old entries; the first side, when `sides` is given it can be left out);
    sides = {"L": minutes, "R": minutes} for a feed on both breasts;
    oz = the bottle amount (a breast feed WITH oz = 'then a bottle', same entry);
    outcome = well / little / none (breast) or finished / left_some / refused (bottle)."""
    out: dict[str, Any] = {}
    clean: dict[str, float] = {}
    for k, v in (sides or {}).items():
        kk = _SIDE_WORDS.get(str(k).strip().lower(), "")
        if kk not in ("L", "R"):
            raise ValueError("sides can only be L and R")
        n = float(v)
        if n < 0:
            raise ValueError("minutes can't be negative")
        clean[kk] = round(n, 1)
    s = _SIDE_WORDS.get((side or "").strip().lower(), "")
    if not s and clean:
        s = next(iter(clean))
    if not s:
        raise ValueError("A feed needs side breast or bottle")
    out["side"] = s
    if clean:
        out["sides"] = clean
        if minutes is None:
            minutes = round(sum(clean.values()), 1)
    if minutes is not None:
        if float(minutes) < 0:
            raise ValueError("minutes can't be negative")
        out["minutes"] = float(minutes)
    out.update(_amount_fields("oz", oz, ml))
    if milk:
        m = {"pumped": "breastmilk", "pumped milk": "breastmilk"}.get(milk.strip().lower(), milk.strip().lower())
        if m not in MILKS:
            raise ValueError("milk must be breastmilk (pumped) or formula")
        out["milk"] = m
    out.update(_amount_fields("left_oz", left_oz, left_ml))
    if outcome:
        oc = str(outcome).strip().lower().replace(" ", "_")
        ok = BOTTLE_OUTCOMES if s == "bottle" else BREAST_OUTCOMES
        if oc not in ok:
            raise ValueError("outcome for a " + ("bottle" if s == "bottle" else "breast feed") + " must be " + ", ".join(ok))
        out["outcome"] = oc
        bottle_given = bool(out.get("oz"))
        # didn't latch with nothing else given, or a refused bottle = an attempt, not a feed
        if oc == "refused" or (oc == "none" and not bottle_given):
            out["attempt"] = True
    if s != "bottle" and out.get("oz"):
        out["then_bottle"] = True
    return out


def family_unit() -> str:
    """The family-wide amount unit ('oz' or 'ml'), stored on the baby profile; both phones follow it.
    Unset means ml (newborn bottles are a few ml; a "7" typed into an oz box was saved as 6.75 oz on 2026-12-26)."""
    from module_packages.daily.backend import baby_profile  # late: baby_profile -> baby_medical -> baby

    return "oz" if baby_profile.get().get("feed_unit") == "oz" else "ml"


def _amt(oz: float, unit: str | None = None, ml: float | None = None) -> str:
    unit = unit or family_unit()
    if unit == "ml":
        return f"{ml:g} ml" if ml is not None else f"{round(oz * ML_PER_OZ)} ml"
    return f"{round(oz, 2):g} oz"


def amount_text(e: dict, key: str = "oz", unit: str | None = None) -> str:
    """An entry's amount in the family unit (or `unit`): exact typed ml when it was entered in ml."""
    return _amt(e[key], unit, e.get("ml" if key == "oz" else "left_ml"))


def _total_text(oz: float) -> str:
    """A total in the family unit (sums are kept in oz; this only converts for display)."""
    return f"{round(oz * ML_PER_OZ)} ml" if family_unit() == "ml" else f"{round(oz, 1):g} oz"


def _mins(m: float) -> str:
    return f"{round(m)}m" if m >= 1 or m == 0 else "<1m"


def feed_label(e: dict, unit: str | None = None) -> str:
    """The one sentence for a feed in the log, e.g. "Tried left, didn't latch"."""
    side, oc = e.get("side"), e.get("outcome")
    milk = {"breastmilk": "pumped milk", "formula": "formula"}.get(e.get("milk") or "", "")
    bottle = ""
    if e.get("oz"):
        bottle = " ".join(x for x in (amount_text(e, "oz", unit), milk) if x)
        if oc == "left_some" or e.get("left_oz"):
            bottle += f", {amount_text(e, 'left_oz', unit) + ' left' if e.get('left_oz') else 'left some'}"
    if side == "bottle":
        if e.get("attempt"):
            return "Tried bottle, refused"
        return "Bottle" + (f" {bottle}" if bottle else "") + (" · finished" if oc == "finished" else "")
    # old entries kept L / R (and both): shown as one "Breast" with the minutes added up
    total = sum((e.get("sides") or {}).values()) if e.get("sides") else (e.get("minutes") or 0)
    parts = f"breast{' ' + _mins(total) if total else ''}"
    if e.get("attempt"):
        return "Tried breast, didn't latch"
    txt = f"Fed {parts}"
    if oc == "none":
        txt = f"{parts[:1].upper() + parts[1:]}, didn't latch"
    elif oc in ("well", "little"):
        txt += " · fed well" if oc == "well" else " · fed a little"
    if bottle:
        txt += f", then bottle {bottle}"
    return txt


# -- writing ---------------------------------------------------------------------


DUP_SECONDS = 120  # the other parent's identical tap this close is almost surely the same event
DUP_KINDS = ("feed", "diaper", "pump")


def _likely_duplicate(rows: list[dict], e: dict) -> dict | None:
    """An identical feed/diaper/pump logged by someone ELSE within two minutes (two phones, or an
    app tap plus a Shortcut). Returns who and how long before, else None. Nothing is dropped."""
    if e["kind"] not in DUP_KINDS:
        return None
    when = datetime.fromisoformat(e["at"])
    for x in reversed(rows):
        if x.get("hidden") or x["kind"] != e["kind"] or x.get("by") == e["by"]:
            continue
        if x.get("side") != e.get("side") or x.get("diaper") != e.get("diaper"):
            continue
        gap = abs((when - datetime.fromisoformat(x["at"])).total_seconds())
        if gap <= DUP_SECONDS:
            return {"id": x["id"], "by": x["by"], "seconds": round(gap)}
    return None


def add_entry(
    user: dict,
    kind: str,
    at: str | None = None,
    side: str | None = None,
    minutes: float | None = None,
    oz: float | None = None,
    diaper: str | None = None,
    end_at: str | None = None,
    note: str = "",
    now: datetime | None = None,
    entry_id: str | None = None,
    source: str | None = None,
    milk: str | None = None,
    outcome: str | None = None,
    sides: dict | None = None,
    left_oz: float | None = None,
    ml: float | None = None,
    left_ml: float | None = None,
    tags: list[str] | None = None,
) -> dict:
    _can_write(user)
    name = user["name"]
    kind = (kind or "").strip().lower()
    if kind not in KINDS:
        raise ValueError("kind must be feed, sleep, diaper, pump, tummy or note")
    when = _parse(at, name, "at", now, past=True) if at else _utc(now)
    e: dict[str, Any] = {
        "id": entry_id or uuid.uuid4().hex[:10],
        "kind": kind,
        "at": _iso(when),
        "by": name,
        "note": (note or "").strip(),
        "created_at": _iso(_utc(now)),
        "hidden": False,
    }
    if source:
        e["source"] = source
    if kind == "feed":
        side, sides, minutes = _new_breast(side, sides, minutes)
        e.update(_feed_fields(side, minutes, oz, milk, outcome, sides, left_oz, ml, left_ml))
        if tags:
            e["tags"] = clean_tags(tags)
    elif kind == "pump":
        s = {"left": "L", "l": "L", "right": "R", "r": "R", "both": "both", "b": "both"}.get(
            (side or "both").strip().lower(), ""
        )
        if not s:
            raise ValueError("A pump needs side L, R or both")
        e["side"] = s
        e.update(_amount_fields("oz", oz, ml))
        if minutes is not None:
            e["minutes"] = float(minutes)
    elif kind == "tummy":
        e["minutes"] = float(minutes if minutes is not None else 5)
    elif kind == "diaper":
        d = (diaper or "").strip().lower()
        if d not in DIAPERS:
            raise ValueError("A diaper needs wet, dirty or both")
        e["diaper"] = d
    elif kind == "sleep":
        if end_at:
            end = _parse(end_at, name, "end_at")
            if end < when:
                raise ValueError("Sleep can't end before it starts")
            e["end_at"] = _iso(end)
        else:
            e["end_at"] = None  # still asleep until stopped
    elif not e["note"]:
        raise ValueError("A note needs text")

    def mutate(cur):
        cur = cur or {"entries": []}
        if entry_id and any(x["id"] == entry_id for x in cur["entries"]):
            return cur  # idempotent (the importer)
        dup = _likely_duplicate(cur["entries"], e)
        if dup:
            e["possible_duplicate"] = dup  # kept, never dropped: the app offers Undo
        cur["entries"].append(e)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return e


def sleep_toggle(user: dict, now: datetime | None = None, at: str | None = None, entry_id: str | None = None) -> dict:
    """The one Sleep button: ends the open sleep if there is one, else starts one.

    `at` = when the button was really tapped (an offline tap sent later);
    `entry_id` = a client id so a retried tap never toggles twice."""
    _can_write(user)
    t = _parse(at, user["name"], "at") if at else _utc(now)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        if entry_id:
            for x in cur["entries"]:
                if x["id"] == entry_id:
                    box["entry"], box["state"] = x, "started"
                    return cur  # this tap already happened
                if x.get("stop_id") == entry_id:
                    box["entry"], box["state"] = x, "stopped"
                    return cur
        for x in reversed(cur["entries"]):
            if x["kind"] == "sleep" and not x.get("hidden") and x.get("end_at") is None:
                x["end_at"] = _iso(max(t, datetime.fromisoformat(x["at"])))
                if entry_id:
                    x["stop_id"] = entry_id
                box["entry"], box["state"] = x, "stopped"
                return cur
        e = {
            "id": entry_id or uuid.uuid4().hex[:10],
            "kind": "sleep",
            "at": _iso(t),
            "end_at": None,
            "by": user["name"],
            "note": "",
            "created_at": _iso(_utc(now)),
            "hidden": False,
        }
        cur["entries"].append(e)
        box["entry"], box["state"] = e, "started"
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return {**box["entry"], "state": box["state"]}


def set_hidden(user: dict, entry_id: str, hidden: bool = True) -> dict:
    """Hide (or restore) an entry. A hidden entry is deleted for good after 30 days (retention.py)."""
    _can_write(user)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        for x in cur["entries"]:
            if x["id"] == entry_id:
                retention.stamp(x, hidden)
                box["e"] = x
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    if "e" not in box:
        raise ValueError("No such baby log entry")
    return box["e"]


def edit_entry(user: dict, entry_id: str, **changes: Any) -> dict:
    """Fix an entry after the fact (time, side, minutes, oz, left_oz, milk, outcome, diaper, note, end_at)."""
    _can_write(user)
    name = user["name"]
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        for x in cur["entries"]:
            if x["id"] != entry_id:
                continue
            y = dict(x)  # validate on a copy; the entry changes only if all of it is fine
            for k, v in changes.items():
                if v is None:
                    continue
                if k in ("at", "end_at"):
                    y[k] = _iso(_parse(v, name, k)) if v != "" else None
                elif k == "outcome":
                    if y["kind"] != "feed":
                        raise ValueError("Only a feed has an outcome")
                    y.update({kk: vv for kk, vv in _feed_fields(y["side"], y.get("minutes"), y.get("oz"), y.get("milk"), v, y.get("sides"), y.get("left_oz"), y.get("ml"), y.get("left_ml")).items() if kk in ("outcome",)})
                    if y.get("outcome") in ("none", "refused") and not (y.get("oz") and y["outcome"] == "none"):
                        y["attempt"] = True
                    else:
                        y.pop("attempt", None)
                elif k in ("oz", "left_oz", "ml", "left_ml"):
                    # a new amount replaces the old one in BOTH units (typed ml stays exact)
                    base = "oz" if k in ("oz", "ml") else "left_oz"
                    ml_key = "ml" if base == "oz" else "left_ml"
                    for dk in (base, ml_key, "unit"):
                        y.pop(dk, None)
                    y.update(_amount_fields(base, v if k in ("oz", "left_oz") else None, v if k in ("ml", "left_ml") else None))
                elif k == "minutes":
                    n = float(v)
                    if n < 0:
                        raise ValueError(f"{k} can't be negative")
                    y[k] = n
                elif k == "side":
                    ok = {"feed": SIDES, "pump": PUMP_SIDES}.get(y["kind"])
                    if ok is None:
                        raise ValueError(f"A {y['kind']} entry has no side")
                    s = {"left": "L", "right": "R", "l": "L", "r": "R", "b": "bottle", "both": "both", "breast": "breast"}.get(
                        str(v).strip().lower(), str(v).strip()
                    )
                    if s.lower() == "bottle":
                        s = "bottle"
                    if s not in ok:
                        raise ValueError("side must be " + ", ".join(ok))
                    y[k] = s
                elif k == "milk":
                    if v and v.lower() not in MILKS:
                        raise ValueError("milk must be breastmilk or formula")
                    y[k] = v.lower()
                elif k == "diaper":
                    if v.lower() not in DIAPERS:
                        raise ValueError("A diaper needs wet, dirty or both")
                    y[k] = v.lower()
                elif k == "note":
                    y[k] = str(v).strip()
                elif k == "tags":
                    if y["kind"] != "feed":
                        raise ValueError("Only a feed has tags")
                    y["tags"] = clean_tags(v)
            if "end_at" in changes and changes["end_at"] is not None:
                y.pop("auto_stopped", None)  # the end time was corrected by hand: no longer a guess
                if y["kind"] == "feed" and y.get("source") == "timer" and "segments" not in y and y.get("end_at") and changes.get("minutes") is None:
                    # a one-side timer feed: its minutes follow the corrected end time
                    mins = round(max(0.0, (datetime.fromisoformat(y["end_at"]) - datetime.fromisoformat(y["at"])).total_seconds() / 60), 1)
                    y["minutes"] = mins
                    if y.get("sides") and len(y["sides"]) == 1:
                        y["sides"] = {next(iter(y["sides"])): mins}
            if y["kind"] == "feed" and y.get("side") in ("breast", "L", "R", "bottle") and any(k in changes and changes[k] is not None for k in ("minutes", "oz", "left_oz", "ml", "left_ml", "side")):
                # derived parts (sides split, outcome, attempt, then_bottle) are rebuilt from the edited numbers
                if changes.get("minutes") is not None:
                    y.pop("sides", None)  # the old per-side split no longer adds up
                if changes.get("side") is not None and x.get("side") != y["side"]:
                    y.pop("sides", None)
                    if y.get("outcome") and y["outcome"] not in (BOTTLE_OUTCOMES if y["side"] == "bottle" else BREAST_OUTCOMES):
                        y.pop("outcome", None)
                for k in ("attempt", "then_bottle"):
                    y.pop(k, None)
                y.update(_feed_fields(y["side"], y.get("minutes"), y.get("oz"), y.get("milk"), y.get("outcome"), y.get("sides"), y.get("left_oz"), y.get("ml"), y.get("left_ml")))
                if "minutes" not in y and x.get("minutes") is not None:
                    y["minutes"] = x["minutes"]
            if y["kind"] == "sleep" and y.get("end_at") and datetime.fromisoformat(y["end_at"]) < datetime.fromisoformat(y["at"]):
                raise ValueError("Sleep can't end before it starts")
            x.clear()
            x.update(y)
            x["edited_by"] = name
            box["e"] = x
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    if "e" not in box:
        raise ValueError("No such baby log entry")
    return box["e"]


# -- reading ---------------------------------------------------------------------


def _local(user: str, iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(_tz(user))


def _shape(user: str, e: dict, unit: str | None = None) -> dict:
    out = dict(e)
    if e["kind"] == "feed":
        out["label"] = feed_label(e, unit)
        out["counts"] = is_feed(e)
    if e["kind"] in ("feed", "pump") and e.get("oz"):
        out["amount_text"] = amount_text(e, "oz", unit)
    out["local_time"] = _local(user, e["at"]).strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ")
    if e["kind"] == "sleep" and e.get("end_at"):  # how long it lasted
        out["duration_minutes"] = max(0, round((datetime.fromisoformat(e["end_at"]) - datetime.fromisoformat(e["at"])).total_seconds() / 60))
    return out


def list_entries(
    user: str,
    date: str | None = None,
    limit: int = 50,
    include_hidden: bool = False,
    now: datetime | None = None,
    unit: str | None = None,
) -> dict:
    settle_timer(_utc(now))
    rows = [e for e in _load() if include_hidden or not e.get("hidden")]
    if date:
        rows = [e for e in rows if _local(user, e["at"]).date().isoformat() == date]
    rows.sort(key=lambda e: e["at"], reverse=True)
    limit = max(1, min(int(limit or 50), 500))
    return {"entries": [_shape(user, e, unit) for e in rows[:limit]], "total": len(rows)}


def _ago(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


# Typical awake time between sleeps by age (weeks): common pediatric-sleep guidance.
# A rough guide that varies a lot from baby to baby; the card says "estimate".
WAKE_WINDOWS = ((5, 45, 60), (9, 60, 90), (13, 75, 120), (18, 90, 150), (27, 120, 180), (40, 150, 210), (53, 180, 240), (10**6, 210, 300))


def wake_window_for(age_days: int) -> tuple[int, int]:
    weeks = max(0, age_days) // 7
    for upto, lo, hi in WAKE_WINDOWS:
        if weeks < upto:
            return lo, hi
    return WAKE_WINDOWS[-1][1], WAKE_WINDOWS[-1][2]


def _baby_age_days(local_today) -> int | None:
    try:
        from module_packages.daily.backend import baby_profile

        born = baby_profile.get().get("birth_date")
        return (local_today - datetime.fromisoformat(born).date()).days if born else None
    except Exception:
        return None


# What pediatric guidance (AAP/HealthyChildren as repeated by practices and apps) calls usual per 24 hours
# in the first days. A guide for a worried parent, never a diagnosis.
NEWBORN_DAYS = 14
EXPECT_WET = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}  # day 6 on: 6 or more
EXPECT_STOOL = {1: 1, 2: 2, 3: 3}  # day 4 on: 3 or more
EXPECT_FEEDS = 8  # 8-12 in 24 hours


def _birth_moment(prof: dict, tz: ZoneInfo) -> datetime | None:
    try:
        d = datetime.fromisoformat(prof["birth_date"]).date()
    except Exception:
        return None
    t = None
    try:
        t = _parse_clock(prof.get("birth_time") or "")
    except Exception:
        t = None
    return datetime.combine(d, t or time(0, 0), tzinfo=tz).astimezone(timezone.utc)


def newborn_block(rows: list[dict], t: datetime, tz: ZoneInfo, prof: dict) -> dict | None:
    """First two weeks: the baby's day of life, the last 24 hours (not since midnight, which resets at
    3 AM) against what is usual for that day, and the visit nudges. None after day 14 or without a birth date."""
    born = _birth_moment(prof, tz)
    if born is None or t < born:
        return None
    age_h = (t - born).total_seconds() / 3600
    day = int(age_h // 24) + 1
    if day > NEWBORN_DAYS:
        return None
    since = max(born, t - timedelta(hours=24))
    wet = dirty = feeds = 0
    for e in rows:
        w = datetime.fromisoformat(e["at"])
        if not (since <= w <= t):
            continue
        if is_feed(e):
            feeds += 1
        elif e["kind"] == "diaper":
            wet += e["diaper"] in ("wet", "both")
            dirty += e["diaper"] in ("dirty", "both")
    want_wet = EXPECT_WET.get(day, 6)
    doctor_wet = prof.get("wet_diaper_min_doctor")
    if isinstance(doctor_wet, int) and not isinstance(doctor_wet, bool) and doctor_wet >= 1:
        want_wet = doctor_wet  # her doctor's number replaces the general chart
    else:
        doctor_wet = None
    want_dirty = EXPECT_STOOL.get(day, 3)

    def row(label, have, want, plus=True, source=None):
        r = {"label": label, "have": have, "want": want, "plus": plus, "ok": have >= want}
        if source:
            r["source"] = source
        return r

    tips = []
    if 2 <= day <= 5:
        tips.append("The first pediatrician visit is usually on day 3 to 5: ask about jaundice and a weight check.")
    if 4 <= day <= NEWBORN_DAYS:
        tips.append("Most babies are back to birth weight by 10 to 14 days; the pediatrician checks it.")
    return {
        "day": day,
        "hours_old": round(age_h),
        "since": _iso(since),
        "partial": age_h < 24,
        "rows": [row("Wet", wet, want_wet, source="per her doctor" if doctor_wet else None), row("Dirty", dirty, want_dirty), row("Feeds", feeds, EXPECT_FEEDS)],
        "tips": tips,
        "note": "A general guide, not medical advice. Call the pediatrician if you are worried or counts stay low.",
    }


def summary(user: str, now: datetime | None = None) -> dict:
    t = _utc(now)
    settle_timer(t)
    tz = _tz(user)
    local_now = t.astimezone(tz)
    day_start = datetime.combine(local_now.date(), time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    rows = [e for e in _load() if not e.get("hidden")]
    rows.sort(key=lambda e: e["at"])

    feeds = counted_feeds(rows)
    diapers = [e for e in rows if e["kind"] == "diaper"]
    sleeps = [e for e in rows if e["kind"] == "sleep"]

    def at(e):
        return datetime.fromisoformat(e["at"])

    last_feed = None
    next_feed = None
    avg_gap = None
    if feeds:
        f = feeds[-1]
        mins = max(0.0, (t - at(f)).total_seconds() / 60)
        last_feed = {
            "id": f["id"],
            "at": f["at"],
            "local_time": _local(user, f["at"]).strftime("%I:%M %p").lstrip("0"),
            "side": f["side"],
            "label": feed_label(f),
            "minutes": f.get("minutes"),
            "oz": f.get("oz"),
            "amount_text": amount_text(f) if f.get("oz") else None,
            "ago_minutes": round(mins),
            "ago": _ago(mins),
            "by": f["by"],
        }
        recent = feeds[-GAP_FEEDS:]
        gaps = [
            (at(b) - at(a)).total_seconds() / 60
            for a, b in zip(recent, recent[1:])
            if 10 <= (at(b) - at(a)).total_seconds() / 60 <= 8 * 60  # skip clusters and the overnight outliers
        ]
        if gaps:
            avg_gap = sum(gaps) / len(gaps)  # info only: never the next-feed time
        nxt, interval = next_feed_at(at(f), tz, feed_settings())
        next_feed = {
            "at": _iso(nxt),
            "local_time": nxt.astimezone(tz).strftime("%I:%M %p").lstrip("0"),
            "interval_minutes": interval,
            "avg_gap_minutes": round(avg_gap) if avg_gap is not None else None,
            "overdue": nxt < t,
            "in_minutes": round((nxt - t).total_seconds() / 60),
            "overdue_minutes": max(0, round((t - nxt).total_seconds() / 60)),
        }

    last_attempt = None
    att = [e for e in rows if e["kind"] == "feed" and e.get("attempt")]
    if att and (not feeds or att[-1]["at"] > feeds[-1]["at"]):  # only worth a line when it is newer than the last real feed
        a_ = att[-1]
        last_attempt = {"id": a_["id"], "at": a_["at"], "label": feed_label(a_), "ago_minutes": round(max(0.0, (t - at(a_)).total_seconds() / 60)), "ago": _ago(max(0.0, (t - at(a_)).total_seconds() / 60))}

    last_diaper = None
    if diapers:
        d = diapers[-1]
        mins = max(0.0, (t - at(d)).total_seconds() / 60)
        last_diaper = {
            "id": d["id"],
            "at": d["at"],
            "local_time": _local(user, d["at"]).strftime("%I:%M %p").lstrip("0"),
            "diaper": d["diaper"],
            "ago_minutes": round(mins),
            "ago": _ago(mins),
            "by": d["by"],
        }

    # sleep so far today: each sleep clipped to [midnight, now]; an open one runs to now
    slept = 0.0
    open_sleep = None
    for s in sleeps:
        start = at(s)
        end = datetime.fromisoformat(s["end_at"]) if s.get("end_at") else t
        if s.get("end_at") is None:
            open_sleep = {"id": s["id"], "at": s["at"], "minutes": round((t - start).total_seconds() / 60)}
        lo, hi = max(start, day_start), min(end, t)
        if hi > lo:
            slept += (hi - lo).total_seconds() / 60

    def today_n(items):
        return sum(1 for e in items if at(e) >= day_start)

    # the last finished sleep and, if the baby is awake, an age-based guess for the next nap
    last_sleep, wake_window = None, None
    done = [x for x in sleeps if x.get("end_at")]
    if done:
        ls = max(done, key=lambda x: x["end_at"])
        woke = datetime.fromisoformat(ls["end_at"])
        last_sleep = {
            "minutes": max(0, round((woke - at(ls)).total_seconds() / 60)),
            "woke_local_time": woke.astimezone(tz).strftime("%I:%M %p").lstrip("0"),
            "awake_minutes": max(0, round((t - woke).total_seconds() / 60)),
        }
        age = _baby_age_days(local_now.date())
        if open_sleep is None and age is not None and age >= 0 and woke <= t:
            lo, hi = wake_window_for(age)
            mid = woke + timedelta(minutes=(lo + hi) / 2)
            wake_window = {
                "estimate": True,
                "age_weeks": age // 7,
                "window_minutes": [lo, hi],
                "next_nap_at": _iso(mid),
                "next_nap_local": mid.astimezone(tz).strftime("%I:%M %p").lstrip("0"),
                "in_minutes": round((mid - t).total_seconds() / 60),
                "overdue": mid < t,
            }

    pumps = [e for e in rows if e["kind"] == "pump"]
    tummies = [e for e in rows if e["kind"] == "tummy"]
    diaper_counts = {"wet": 0, "dirty": 0}
    for d in diapers:
        if at(d) >= day_start:
            if d["diaper"] in ("wet", "both"):
                diaper_counts["wet"] += 1
            if d["diaper"] in ("dirty", "both"):
                diaper_counts["dirty"] += 1

    try:
        from module_packages.daily.backend import baby_profile

        newborn = newborn_block(rows, t, tz, baby_profile.get())
    except Exception:
        newborn = None
    card = {
        "now": _iso(t),
        "newborn": newborn,
        "last_feed": last_feed,
        "next_feed": next_feed,
        "last_diaper": last_diaper,
        "sleeping": open_sleep,
        "sleep_today_minutes": round(slept),
        "sleep_today": _ago(slept) if slept else "0m",
        "last_sleep": last_sleep,
        "wake_window": wake_window,
        "feeds_today": today_n(feeds),
        "attempts_today": today_n([e for e in rows if e["kind"] == "feed" and e.get("attempt")]),
        "last_attempt": last_attempt,
        "feed_timer": timer_view(_timer_raw(), t, user),
        "diapers_today": today_n(diapers),
        "wet_today": diaper_counts["wet"],
        "dirty_today": diaper_counts["dirty"],
        "pumps_today": today_n(pumps),
        "pumped_oz_today": round(sum(e.get("oz") or 0 for e in pumps if at(e) >= day_start), 1),
        "unit": family_unit(),
        "feed_settings": feed_settings(),
        "pumped_today_text": _total_text(sum(e.get("oz") or 0 for e in pumps if at(e) >= day_start)),
        "tummy_today_minutes": round(sum(e.get("minutes") or 0 for e in tummies if at(e) >= day_start)),
    }
    try:
        from module_packages.daily.backend import baby_alerts

        card["handoff"] = baby_alerts.handoff(card)
    except Exception:  # the hand-off line is a bonus: never break the card
        card["handoff"] = None
    return card


# -- the open feed timer (on the server, so both phones see it) --------------------
#
# Lives in the SAME stored value as the entries (`cur["timer"]`), so stopping it writes the entry and
# closes the timer in one atomic update. A cancelled timer moves to `cur["timer_history"]` (kept).
# timer = {"id", "started_at", "by", "segments": [{"type": "breast"|"bottle" (old: "L"|"R"), "at", "by"}]}; the entry
# written on stop gets the timer's id as its own id, so a double stop returns the same entry.


def _timer_raw() -> dict | None:
    return user_kv.get(FAMILY_STORE, KEY, {"entries": []}).get("timer")


MIS_TAP_SECONDS = 20  # a side held for less than this was a mis-tap: its time is not kept


def _segment_minutes(timer: dict, end: datetime, final: bool = False) -> dict[str, float]:
    """Minutes per side/bottle, from the segments (switching keeps each side's minutes).
    final=True (the stop): a last segment under 20 s is dropped when an earlier one exists, and
    every kept side shows at least 1 minute."""
    segs = timer["segments"]
    if final and _last_is_blip(segs, end):
        end = datetime.fromisoformat(segs[-1]["at"])
        segs = segs[:-1]
    out: dict[str, float] = {}
    for i, sg in enumerate(segs):
        a = datetime.fromisoformat(sg["at"])
        b = min(datetime.fromisoformat(segs[i + 1]["at"]), end) if i + 1 < len(segs) else end
        out[sg["type"]] = out.get(sg["type"], 0.0) + max(0.0, (b - a).total_seconds() / 60)
    if final:
        return {k: max(1.0, round(v, 1)) for k, v in out.items()}
    return {k: round(v, 1) for k, v in out.items()}


def _last_is_blip(segs: list[dict], end: datetime) -> bool:
    return len(segs) > 1 and (end - datetime.fromisoformat(segs[-1]["at"])).total_seconds() < MIS_TAP_SECONDS


def timer_view(timer: dict | None, t: datetime, user: str = "") -> dict | None:
    if not timer:
        return None
    started = datetime.fromisoformat(timer["started_at"])
    elapsed = max(0.0, (t - started).total_seconds() / 60)
    cur = timer["segments"][-1]
    return {
        "id": timer["id"],
        "started_at": timer["started_at"],
        "started_by": timer["by"],
        "type": cur["type"],
        "type_since": cur["at"],
        "switched_by": cur.get("by"),
        "segments": timer["segments"],
        "minutes_by_type": _segment_minutes(timer, t),
        "elapsed_minutes": round(elapsed, 1),
        "long_running": elapsed >= LONG_FEED_MINUTES,  # the card asks "Still feeding?"
        "limit_minutes": timer_limit(),  # past this the server stops it by itself (settle_timer)
    }


def feed_side_mode() -> str:
    """'both' (alternate L/R), 'L' or 'R' (one side for now). Family-wide, stored on the baby profile."""
    from module_packages.daily.backend import baby_profile  # late: baby_profile -> baby_medical -> baby

    m = baby_profile.get().get("feed_side_mode")
    return m if m in ("L", "R") else "both"


def _suggest_type(rows: list[dict]) -> str:
    return "breast"  # no left/right any more: the timer starts on breast (bottle is one tap)


def _type(v: Any) -> str:
    s = _SIDE_WORDS.get(str(v or "").strip().lower(), "")
    if not s:
        raise ValueError("type must be breast or bottle")
    return "breast" if s in ("L", "R") else s


def feed_timer_get(user: dict, now: datetime | None = None) -> dict:
    t = _utc(now)
    settle_timer(t)
    cur = user_kv.get(FAMILY_STORE, KEY, {"entries": []})
    return {"timer": timer_view(cur.get("timer"), t), "suggest": _suggest_type(cur.get("entries", []))}


def feed_timer_start(user: dict, type: str | None = None, at: str | None = None, timer_id: str | None = None, now: datetime | None = None) -> dict:
    """Start the feed timer. If one is already running (the other parent started it) it is
    returned as it is: state 'running'. `at` = the real tap time of a queued/late start."""
    _can_write(user)
    t = _utc(now)
    settle_timer(t)  # a forgotten timer is closed first, so a new feed can start
    when = min(_parse(at, user["name"], "at"), t) if at else t
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        if cur.get("timer"):
            box["state"] = "running"
            return cur
        if timer_id and any(h.get("id") == timer_id for h in cur.get("timer_history", [])):
            box["state"] = "cancelled"  # a retried start after the feed was thrown away
            return cur
        if timer_id and any(x["id"] == timer_id for x in cur["entries"]):
            box["state"] = "already_stopped"  # a retried start after the feed was finished
            return cur
        kind = _type(type) if type else _suggest_type(cur["entries"])
        cur["timer"] = {
            "id": timer_id or uuid.uuid4().hex[:10],
            "started_at": _iso(when),
            "by": user["name"],
            "segments": [{"type": kind, "at": _iso(when), "by": user["name"]}],
        }
        box["state"] = "started"
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return {"state": box["state"], **feed_timer_get(user, t)}


def feed_timer_switch(user: dict, type: str, timer_id: str | None = None, now: datetime | None = None) -> dict:
    """Breast / Bottle on the running timer. Switching keeps every side's minutes."""
    _can_write(user)
    t = _utc(now)
    settle_timer(t)
    kind = _type(type)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        tm = cur.get("timer")
        if not tm or (timer_id and tm["id"] != timer_id):
            raise ValueError("No feed is running (it may have been stopped on the other phone).")
        if tm["segments"][-1]["type"] != kind:
            at_ = max(t, datetime.fromisoformat(tm["segments"][-1]["at"]))
            if (at_ - datetime.fromisoformat(tm["segments"][-1]["at"])).total_seconds() < MIS_TAP_SECONDS:
                tm["segments"].pop()  # the side just left was a mis-tap: its time is not kept
                if tm["segments"] and tm["segments"][-1]["type"] == kind:
                    return cur  # back on the side before the blip: carry on with that one
            tm["segments"].append({"type": kind, "at": _iso(at_), "by": user["name"]})
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return feed_timer_get(user, t)


def _timer_entry(tm: dict, end: datetime, by: str, t: datetime, fields_in: dict, note: str = "", tags=None, auto: bool = False) -> dict:
    """Build the entry for a timer closed at `end`. Past the limit the end is capped at start+limit
    and the entry is marked auto_stopped (it can be corrected by editing the end time)."""
    started = datetime.fromisoformat(tm["started_at"])
    cap = started + timedelta(minutes=timer_limit())
    if end > cap:
        end, auto = cap, True
    segs = [sg for sg in tm["segments"] if datetime.fromisoformat(sg["at"]) < end] or tm["segments"][:1]
    tm = {**tm, "segments": segs}
    mins = _segment_minutes(tm, end, final=True)
    if _last_is_blip(tm["segments"], end):
        tm["segments"] = tm["segments"][:-1]  # the final mis-tap is not in the record either
    breast = {k: v for k, v in mins.items() if k in ("breast", "L", "R")}  # L / R: a timer already running
    bottle_min = mins.get("bottle")
    f = fields_in
    if breast:
        fields = _feed_fields("breast", round(sum(breast.values()), 1), f.get("oz"), f.get("milk"), f.get("outcome"), None, f.get("left_oz"), f.get("ml"), f.get("left_ml"))
        if bottle_min and not fields.get("oz") and f.get("outcome") != "none":
            fields["then_bottle"] = True
    else:
        fields = _feed_fields("bottle", bottle_min, f.get("oz"), f.get("milk"), f.get("outcome"), None, f.get("left_oz"), f.get("ml"), f.get("left_ml"))
    e = {
        "id": tm["id"], "kind": "feed", "at": tm["started_at"], "end_at": _iso(end), "by": tm["by"],
        "stopped_by": "auto" if auto and by == "auto" else by, "note": (note or "").strip(), "created_at": _iso(t), "hidden": False,
        "source": "timer", **fields,
    }
    if auto:
        e["auto_stopped"] = True
    if tags:
        e["tags"] = clean_tags(tags)
    if len(set(sg["type"] for sg in tm["segments"])) > 1:
        e["segments"] = tm["segments"]  # the full left/right/bottle sequence, for the record
    return e


def _fill_auto(x: dict, oz, milk, outcome, left_oz, ml, left_ml, note, tags) -> None:
    """The timer stopped itself while the finish sheet was open: the sheet's answers go onto that entry."""
    if any(v not in (None, "") for v in (oz, ml, milk, outcome, left_oz, left_ml)):
        side = x["side"]
        fx = _feed_fields(side, x.get("minutes"), oz if oz is not None or ml is not None else x.get("oz"), milk or x.get("milk"), outcome or x.get("outcome"), x.get("sides"), left_oz, ml, left_ml)
        for k in ("attempt", "then_bottle"):
            x.pop(k, None)
        x.update(fx)
    if note:
        x["note"] = str(note).strip()
    if tags:
        x["tags"] = clean_tags(tags)


def settle_timer(t: datetime) -> bool:
    """A feed timer older than the limit stops by itself and is saved with its end capped at
    start+limit, marked auto_stopped. Runs whenever the baby log is read or written, on the
    server, so it works even when the app was closed. Returns True when it closed one."""
    tm = _timer_raw()
    if not tm or t < datetime.fromisoformat(tm["started_at"]) + timedelta(minutes=timer_limit()):
        return False
    box: dict[str, Any] = {"done": False}

    def mutate(cur):
        cur = cur or {"entries": []}
        tm2 = cur.get("timer")
        if not tm2 or t < datetime.fromisoformat(tm2["started_at"]) + timedelta(minutes=timer_limit()):
            return cur
        end = datetime.fromisoformat(tm2["started_at"]) + timedelta(minutes=timer_limit())
        cur["entries"].append(_timer_entry(tm2, end, "auto", t, {}, auto=True))
        cur["timer"] = None
        box["done"] = True
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return box["done"]


def feed_timer_stop(
    user: dict,
    outcome: str | None = None,
    oz: float | None = None,
    milk: str | None = None,
    left_oz: float | None = None,
    note: str = "",
    timer_id: str | None = None,
    stopped_at: str | None = None,
    now: datetime | None = None,
    ml: float | None = None,
    left_ml: float | None = None,
    tags: list[str] | None = None,
) -> dict:
    """Stop and finish in ONE atomic call: writes the entry (sides with their minutes, outcome,
    optional bottle part) and closes the timer. A second stop (double tap, other phone) returns
    the same entry with state 'already_stopped' and writes nothing."""
    _can_write(user)
    t = _utc(now)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        tm = cur.get("timer")
        if not tm or (timer_id and tm["id"] != timer_id):
            for x in cur["entries"]:
                if timer_id and x["id"] == timer_id:
                    if x.get("auto_stopped") and any(v not in (None, "", []) for v in (oz, ml, milk, outcome, left_oz, left_ml, note, tags)):
                        _fill_auto(x, oz, milk, outcome, left_oz, ml, left_ml, note, tags)  # the finish sheet was open when it timed out
                    box["entry"], box["state"] = x, "already_stopped"
                    return cur
            raise ValueError("No feed is running (it may have been stopped on the other phone).")
        end = t
        if stopped_at:  # the real Stop tap, not the later Save tap; bad values fall back to now
            try:
                sa = _parse(stopped_at, user["name"], "stopped_at")
                end = max(min(sa, t), datetime.fromisoformat(tm["segments"][-1]["at"]))
            except Exception:
                end = t
        e = _timer_entry(tm, end, user["name"], t, fields_in=dict(oz=oz, milk=milk, outcome=outcome, left_oz=left_oz, ml=ml, left_ml=left_ml), note=note, tags=tags)
        cur["entries"].append(e)
        cur["timer"] = None
        box["entry"], box["state"] = e, "stopped"
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return {"state": box["state"], "entry": _shape(user["name"], box["entry"])}


def feed_timer_cancel(user: dict, timer_id: str | None = None, now: datetime | None = None) -> dict:
    """Throw the running feed away (the UI asks first). Nothing is deleted: the timer moves to
    `timer_history` in the stored log."""
    _can_write(user)
    t = _utc(now)

    def mutate(cur):
        cur = cur or {"entries": []}
        tm = cur.get("timer")
        if tm and (not timer_id or tm["id"] == timer_id):
            cur.setdefault("timer_history", []).append({**tm, "cancelled_at": _iso(t), "cancelled_by": user["name"]})
            cur["timer"] = None
        elif timer_id and any(h.get("id") == timer_id for h in cur.get("timer_history", [])):
            pass  # already cancelled (double tap / other phone): fine
        elif timer_id:
            raise ValueError("That feed isn't running (it may have been stopped on the other phone).")
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return {"state": "cancelled", **feed_timer_get(user, t)}


# -- one-time import from the "Family/Baby Log" note -------------------------------


def _row_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _parse_date(text: str, tz: ZoneInfo) -> datetime | None:
    text = re.sub(r"\s+", " ", text.strip().replace(".", ""))
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    # no year: assume this year (a year is added before parsing so Feb 29 works)
    year = datetime.now(tz).year
    for fmt in ("%m/%d", "%b %d", "%B %d"):
        try:
            return datetime.strptime(f"{text} {year}", fmt + " %Y")
        except ValueError:
            continue
    return None


def _parse_clock(text: str) -> time | None:
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*([AaPp]\.?[Mm]\.?)?\s*", text)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        h = h % 12 + (12 if m.group(3).lower().startswith("p") else 0)
    return time(h, mi) if h <= 23 and mi <= 59 else None


def parse_note_rows(content: str, user: str) -> list[dict]:
    """Rows of the note's markdown table -> entry fields (never invents data:
    what can't be read stays in `note`)."""
    tz = _tz(user)
    out = []
    for line in content.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = _row_cells(line)
        if len(cells) < 3 or set("".join(cells)) <= set("-: "):
            continue
        d = _parse_date(cells[0], tz)
        c = _parse_clock(cells[1])
        if d is None or c is None:  # header row or junk
            continue
        what, notes = cells[2], (cells[3] if len(cells) > 3 else "")
        blob = f"{what} {notes}".lower()
        when = datetime.combine(d.date(), c, tzinfo=tz).astimezone(timezone.utc)
        row: dict[str, Any] = {"at": _iso(when), "note": notes, "raw": line.strip()}
        what_feed = bool(re.search(r"feed|nurs|bottle|breast|fed\b", what.lower())) and not re.search(
            r"diaper|wet|dirty|poop|pee|bm\b", what.lower()
        )
        if not what_feed and re.search(r"diaper|wet|dirty|poop|pee|bm\b", blob):
            both = ("wet" in blob or "pee" in blob) and ("dirty" in blob or "poop" in blob or "bm" in blob)
            row["kind"], row["diaper"] = "diaper", "both" if both else ("dirty" if re.search(r"dirty|poop|bm\b", blob) else "wet")
        elif what_feed or re.search(r"feed|nurs|bottle|breast|fed\b", blob):
            row["kind"] = "feed"
            row["side"] = (
                "bottle" if "bottle" in blob
                else "breast" if re.search(r"\bleft\b|\bl\b|\bright\b|\br\b|breast", blob)
                else "bottle"
            )
            m = re.search(r"(\d+(?:\.\d+)?)\s*(?:min|m\b)", blob)
            if m:
                row["minutes"] = float(m.group(1))
            m = re.search(r"(\d+(?:\.\d+)?)\s*oz", blob)
            if m:
                row["oz"] = float(m.group(1))
            if row["side"] == "bottle" and "bottle" not in blob:
                row["note"] = f"{what} {notes}".strip()  # side unclear: keep the words
        elif re.search(r"sleep|nap", blob):
            row["kind"] = "note"  # an old row has no end time: keep it as words
            row["note"] = f"Sleep: {what} {notes}".strip()
        else:
            row["kind"] = "note"
            row["note"] = f"{what} {notes}".strip()
        out.append(row)
    return out


def import_from_note(user: dict, force: bool = False) -> dict:
    """Copy the rows of the note "Family/Baby Log" into the log, once. Each row
    gets an id from its own text, so running it again adds nothing. Looks only
    where this person may read (their own notes + family notes)."""
    from services import notes_service

    name = user["name"]
    if not force and user_kv.get(FAMILY_STORE, IMPORT_KEY, None):
        return {"imported": 0, "skipped": "already imported"}
    found = notes_service.find_note_store(
        name, user.get("feature_role") or "member", user.get("role") == "admin", NOTE_PATH
    )
    if not found:
        return {"imported": 0, "skipped": "no note"}
    note = notes_service.get_note(found[0], NOTE_PATH)
    if not note:
        return {"imported": 0, "skipped": "no note"}
    n = 0
    have = {e["id"] for e in _load()}
    for r in parse_note_rows(note["content"], name):
        rid = "imp-" + hashlib.sha1(r["raw"].encode()).hexdigest()[:10]
        if rid in have:
            continue
        kw = {k: r[k] for k in ("side", "minutes", "oz", "diaper") if k in r}
        try:
            add_entry(user, r["kind"], at=r["at"], note=r["note"], entry_id=rid, source="note-import", **kw)
        except ValueError:
            try:  # keep the row's raw text as a note rather than lose it
                add_entry(user, "note", at=r["at"], note=r["raw"], entry_id=rid, source="note-import")
            except ValueError:
                continue
        have.add(rid)
        n += 1
    user_kv.set(FAMILY_STORE, IMPORT_KEY, {"at": _iso(_utc(None)), "rows": n})
    return {"imported": n}


def day_report(user: str, days: int = 7, now: datetime | None = None) -> dict:
    """Per-day totals for the last `days` local days (today included): the
    numbers a pediatrician asks for. Facts only, no advice."""
    days = max(1, min(int(days or 7), 31))
    t = _utc(now)
    tz = _tz(user)
    today = t.astimezone(tz).date()
    rows = [e for e in _load() if not e.get("hidden")]
    out = []
    for back in range(days - 1, -1, -1):
        d = today - timedelta(days=back)
        lo = datetime.combine(d, time(0, 0), tzinfo=tz).astimezone(timezone.utc)
        hi = min(lo + timedelta(days=1), t)
        day = [e for e in rows if lo <= datetime.fromisoformat(e["at"]) < lo + timedelta(days=1)]
        slept = 0.0
        for e in rows:
            if e["kind"] != "sleep":
                continue
            a = datetime.fromisoformat(e["at"])
            b = datetime.fromisoformat(e["end_at"]) if e.get("end_at") else t
            s_, f_ = max(a, lo), min(b, hi)
            if f_ > s_:
                slept += (f_ - s_).total_seconds() / 60
        feeds = counted_feeds(day)
        dia = [e for e in day if e["kind"] == "diaper"]
        out.append({
            "date": d.isoformat(),
            "feeds": len(feeds),
            "bottle_oz": round(sum(e.get("oz") or 0 for e in feeds), 1),  # incl. a bottle after a breast feed
            "attempts": sum(1 for e in day if e["kind"] == "feed" and e.get("attempt")),
            "wet": sum(1 for e in dia if e["diaper"] in ("wet", "both")),
            "dirty": sum(1 for e in dia if e["diaper"] in ("dirty", "both")),
            "sleep_minutes": round(slept),
            "pumped_oz": round(sum(e.get("oz") or 0 for e in day if e["kind"] == "pump"), 1),
            "bottle_text": _total_text(sum(e.get("oz") or 0 for e in feeds)),
            "pumped_text": _total_text(sum(e.get("oz") or 0 for e in day if e["kind"] == "pump")),
            "tummy_minutes": round(sum(e.get("minutes") or 0 for e in day if e["kind"] == "tummy")),
        })
    full = out[:-1] or out  # today is still going: leave it out of the averages
    n = len(full)
    avg = lambda k: round(sum(x[k] for x in full) / n, 1)
    return {"days": out, "averages": {"feeds": avg("feeds"), "wet": avg("wet"), "dirty": avg("dirty"),
                                      "sleep_minutes": round(sum(x["sleep_minutes"] for x in full) / n)},
            "averages_over_days": n}


def card(user: dict, now: datetime | None = None) -> dict:
    """What the Today card needs; also runs the one-time import on first use."""
    try:
        import_from_note(user)
    except Exception:  # the card must never break because of a note
        pass
    return summary(user["name"], now)
