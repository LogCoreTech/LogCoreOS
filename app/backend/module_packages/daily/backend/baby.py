"""The baby log: feeds, sleep, diapers and notes, shared by the whole family.

One JSON value in `user_kv` under the family store (`_household`, key
"baby_log_v1"), so every family member sees the same log and nobody outside
this household can (a different instance has its own database). Nothing is
ever deleted: "removing" an entry hides it (`hidden: true`), and it can be
restored. Each entry records who logged it (`by`).

Times are stored as UTC ISO strings ("2026-12-25T09:10:00+00:00") and shown in
the viewer's own timezone. Every function takes `now` (a UTC datetime) so
tests never depend on the clock."""

import hashlib
import re
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from services import auth_service, family_scope
from services.store import user_kv
from services.store.scoped import FAMILY_STORE

KEY = "baby_log_v1"
IMPORT_KEY = "baby_log_import_v1"
NOTE_PATH = "Family/Baby Log"
KINDS = ("feed", "sleep", "diaper", "note", "pump", "tummy")
MILKS = ("breastmilk", "formula")
PUMP_SIDES = ("L", "R", "both")
SIDES = ("L", "R", "bottle")
DIAPERS = ("wet", "dirty", "both")
GAP_FEEDS = 8  # the last N feeds feed the "next feed around" average


def _utc(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _tz(user: str) -> ZoneInfo:
    try:
        return ZoneInfo(auth_service.get_user_timezone(user))
    except Exception:
        return ZoneInfo("UTC")


def _parse(value: Any, user: str, name: str = "time") -> datetime:
    """An ISO string. With no offset it is read in the person's own timezone;
    a bare time like "03:10" means that time today (or yesterday if that is
    still in the future, so "fed at 11:50 PM" said at 12:10 AM is right)."""
    text = str(value).strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])?", text)
    tz = _tz(user)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if m.group(3):
            h = h % 12 + (12 if m.group(3).lower() == "pm" else 0)
        if h > 23 or mi > 59:
            raise ValueError(f"{name} must be a time like 3:10 AM or 2026-12-25T03:10")
        local_now = datetime.now(timezone.utc).astimezone(tz)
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
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _load() -> list[dict]:
    return user_kv.get(FAMILY_STORE, KEY, {"entries": []}).get("entries", [])


def _can_write(user: dict) -> None:
    if family_scope.is_guest(user):
        raise ValueError("Guests can't add to the baby log.")


# -- writing ---------------------------------------------------------------------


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
) -> dict:
    _can_write(user)
    name = user["name"]
    kind = (kind or "").strip().lower()
    if kind not in KINDS:
        raise ValueError("kind must be feed, sleep, diaper, pump, tummy or note")
    when = _parse(at, name, "at") if at else _utc(now)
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
        s = (side or "").strip()
        s = {"left": "L", "l": "L", "right": "R", "r": "R", "bottle": "bottle", "b": "bottle"}.get(
            s.lower(), ""
        )
        if not s:
            raise ValueError("A feed needs side L, R or bottle")
        e["side"] = s
        if minutes is not None:
            e["minutes"] = float(minutes)
        if oz is not None:
            e["oz"] = float(oz)
        if milk:
            m = milk.strip().lower()
            if m not in MILKS:
                raise ValueError("milk must be breastmilk or formula")
            e["milk"] = m
    elif kind == "pump":
        s = {"left": "L", "l": "L", "right": "R", "r": "R", "both": "both", "b": "both"}.get(
            (side or "both").strip().lower(), ""
        )
        if not s:
            raise ValueError("A pump needs side L, R or both")
        e["side"] = s
        if oz is not None:
            e["oz"] = float(oz)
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
        cur["entries"].append(e)
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return e


def sleep_toggle(user: dict, now: datetime | None = None) -> dict:
    """The one Sleep button: ends the open sleep if there is one, else starts one."""
    _can_write(user)
    t = _utc(now)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        for x in reversed(cur["entries"]):
            if x["kind"] == "sleep" and not x.get("hidden") and x.get("end_at") is None:
                x["end_at"] = _iso(max(t, datetime.fromisoformat(x["at"])))
                box["entry"], box["state"] = x, "stopped"
                return cur
        e = {
            "id": uuid.uuid4().hex[:10],
            "kind": "sleep",
            "at": _iso(t),
            "end_at": None,
            "by": user["name"],
            "note": "",
            "created_at": _iso(t),
            "hidden": False,
        }
        cur["entries"].append(e)
        box["entry"], box["state"] = e, "started"
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    return {**box["entry"], "state": box["state"]}


def set_hidden(user: dict, entry_id: str, hidden: bool = True) -> dict:
    """Hide (or restore) an entry. Nothing is ever deleted."""
    _can_write(user)
    box: dict[str, Any] = {}

    def mutate(cur):
        cur = cur or {"entries": []}
        for x in cur["entries"]:
            if x["id"] == entry_id:
                x["hidden"] = bool(hidden)
                box["e"] = x
        return cur

    user_kv.update(FAMILY_STORE, KEY, mutate, {"entries": []})
    if "e" not in box:
        raise ValueError("No such baby log entry")
    return box["e"]


def edit_entry(user: dict, entry_id: str, **changes: Any) -> dict:
    """Fix an entry after the fact (time, side, minutes, oz, milk, diaper, note, end_at)."""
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
                elif k in ("minutes", "oz"):
                    n = float(v)
                    if n < 0:
                        raise ValueError(f"{k} can't be negative")
                    y[k] = n
                elif k == "side":
                    ok = {"feed": SIDES, "pump": PUMP_SIDES}.get(y["kind"])
                    if ok is None:
                        raise ValueError(f"A {y['kind']} entry has no side")
                    s = {"left": "L", "right": "R", "l": "L", "r": "R", "b": "bottle", "both": "both"}.get(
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


def _shape(user: str, e: dict) -> dict:
    out = dict(e)
    out["local_time"] = _local(user, e["at"]).strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ")
    return out


def list_entries(
    user: str,
    date: str | None = None,
    limit: int = 50,
    include_hidden: bool = False,
    now: datetime | None = None,
) -> dict:
    rows = [e for e in _load() if include_hidden or not e.get("hidden")]
    if date:
        rows = [e for e in rows if _local(user, e["at"]).date().isoformat() == date]
    rows.sort(key=lambda e: e["at"], reverse=True)
    limit = max(1, min(int(limit or 50), 500))
    return {"entries": [_shape(user, e) for e in rows[:limit]], "total": len(rows)}


def _ago(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def summary(user: str, now: datetime | None = None) -> dict:
    t = _utc(now)
    tz = _tz(user)
    local_now = t.astimezone(tz)
    day_start = datetime.combine(local_now.date(), time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    rows = [e for e in _load() if not e.get("hidden")]
    rows.sort(key=lambda e: e["at"])

    feeds = [e for e in rows if e["kind"] == "feed"]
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
            "minutes": f.get("minutes"),
            "oz": f.get("oz"),
            "ago_minutes": round(mins),
            "ago": _ago(mins),
            "by": f["by"],
            # breast feeds alternate: suggest the other side next
            "next_side": {"L": "R", "R": "L"}.get(f["side"]),
        }
        recent = feeds[-GAP_FEEDS:]
        gaps = [
            (at(b) - at(a)).total_seconds() / 60
            for a, b in zip(recent, recent[1:])
            if 10 <= (at(b) - at(a)).total_seconds() / 60 <= 8 * 60  # skip clusters and the overnight outliers
        ]
        if gaps:
            avg_gap = sum(gaps) / len(gaps)
            nxt = at(f) + timedelta(minutes=avg_gap)
            next_feed = {
                "at": _iso(nxt),
                "local_time": nxt.astimezone(tz).strftime("%I:%M %p").lstrip("0"),
                "avg_gap_minutes": round(avg_gap),
                "overdue": nxt < t,
                "in_minutes": round((nxt - t).total_seconds() / 60),
            }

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

    pumps = [e for e in rows if e["kind"] == "pump"]
    tummies = [e for e in rows if e["kind"] == "tummy"]
    diaper_counts = {"wet": 0, "dirty": 0}
    for d in diapers:
        if at(d) >= day_start:
            if d["diaper"] in ("wet", "both"):
                diaper_counts["wet"] += 1
            if d["diaper"] in ("dirty", "both"):
                diaper_counts["dirty"] += 1

    return {
        "now": _iso(t),
        "last_feed": last_feed,
        "next_feed": next_feed,
        "last_diaper": last_diaper,
        "sleeping": open_sleep,
        "sleep_today_minutes": round(slept),
        "sleep_today": _ago(slept) if slept else "0m",
        "feeds_today": today_n(feeds),
        "diapers_today": today_n(diapers),
        "wet_today": diaper_counts["wet"],
        "dirty_today": diaper_counts["dirty"],
        "pumps_today": today_n(pumps),
        "pumped_oz_today": round(sum(e.get("oz") or 0 for e in pumps if at(e) >= day_start), 1),
        "tummy_today_minutes": round(sum(e.get("minutes") or 0 for e in tummies if at(e) >= day_start)),
    }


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
                else "L" if re.search(r"\bleft\b|\bl\b", blob)
                else "R" if re.search(r"\bright\b|\br\b", blob)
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


def card(user: dict, now: datetime | None = None) -> dict:
    """What the Today card needs; also runs the one-time import on first use."""
    try:
        import_from_note(user)
    except Exception:  # the card must never break because of a note
        pass
    return summary(user["name"], now)
