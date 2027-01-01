"""Busy: the only thing other grown-ups learn about a person's PRIVATE time
(owner, 2027-01-01). A person switches it on for their own calendar (off by
default, stored on their account as `share_busy`). Other Parents then get
their private time blocks and private timed events as plain stretches:
who, which day, from, to. Nothing else leaves the server: no title, kind,
note or id. Guests and Kids get nothing.

Available blocks are left out: they are hours a person can be reached, not
filled time. Private timed events count when they end the same day or run
past midnight into the next; all-day and longer ones are left out.
Overlapping stretches are merged, so the shape of the blocks doesn't show.
"""

from datetime import date, timedelta
from typing import Any

from module_packages.calendar.backend import time_blocks
from services import auth_service, family_scope
from services.store.events import EVENTS
from services.store.time_blocks import TIME_BLOCKS

SETTING = "share_busy"


def is_sharing(user_name: str) -> bool:
    user = auth_service.get_user_by_name(user_name)
    return bool(user) and user.get(SETTING) is True and family_scope.is_parent(user)


def set_sharing(user: dict, on: bool) -> None:
    auth_service.update_user(user["id"], {SETTING: bool(on)})


def _minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def _event_windows(person: str, start: date, end: date):
    for ev in EVENTS.rows.items(person):  # private records only
        begins, ends = ev.get("start_time"), ev.get("end_time")
        if ev.get("all_day", True) or not begins or not ends or begins == ends:
            continue
        try:
            first = date.fromisoformat(ev["start_date"])
            last = date.fromisoformat(ev.get("end_date") or ev["start_date"])
        except (KeyError, TypeError, ValueError):
            continue
        overnight_next = last == first + timedelta(days=1) and ends < begins
        if (last == first or overnight_next) and start <= first <= end:
            yield first.isoformat(), begins, ends


def _person_busy(person: str, start: date, end: date) -> list[dict[str, Any]]:
    blocks = [b for b in TIME_BLOCKS.rows.items(person) if b.get("kind") != "available"]
    by_day: dict[str, list[tuple[int, int]]] = {}

    def _put(day: str, begins: str, ends: str) -> None:
        a, b = _minutes(begins), _minutes(ends)
        by_day.setdefault(day, []).append((a, b if b > a else b + 1440))

    for day in time_blocks.occurrences(blocks, start, end):
        for b in day["blocks"]:
            _put(day["date"], b["start_time"], b["end_time"])
    for day, begins, ends in _event_windows(person, start, end):
        _put(day, begins, ends)

    out = []
    for day in sorted(by_day):
        merged: list[list[int]] = []
        for a, b in sorted(by_day[day]):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        for a, b in merged:
            b = min(b, a + 1439)
            out.append(
                {
                    "person": person,
                    "date": day,
                    "start_time": _hhmm(a),
                    "end_time": _hhmm(b),
                    "ends_next_day": b >= 1440,
                }
            )
    return out


def busy_for(viewer_name: str, start: date, end: date, person: str | None = None) -> list[dict]:
    """Other people's Busy stretches this viewer may see, by day then time.
    The viewer is looked up fresh: only a Parent gets any."""
    if end < start:
        raise ValueError("end_date must not be before start_date")
    if (end - start).days + 1 > time_blocks.MAX_RANGE_DAYS:
        raise ValueError(f"Ask for at most {time_blocks.MAX_RANGE_DAYS} days at a time.")
    viewer = auth_service.get_user_by_name(viewer_name)
    if not viewer or not family_scope.is_parent(viewer):
        return []
    names = [
        u["name"]
        for u in auth_service.all_users()
        if u["name"] != viewer_name
        and (person is None or u["name"] == person)
        and u.get(SETTING) is True
        and family_scope.is_parent(u)
    ]
    out = [entry for name in names for entry in _person_busy(name, start, end)]
    out.sort(key=lambda e: (e["date"], e["start_time"], e["person"]))
    return out
