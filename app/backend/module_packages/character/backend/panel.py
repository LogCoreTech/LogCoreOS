"""Character Panel data: one read that shapes a person's own records by age.

One data model for life. The panel owns nothing; it reads the person's
self-Contact (every profile field stays there), the Today chain, Goals, Tasks
and, when this person IS the household baby, the baby log. The age mode only
changes which sections are sent. A stat with no data behind it is left out:
no fake numbers. Predictions say `estimate`; medical lines say `guideline`."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from services import auth_service, contacts_service

BABY_DAYS = 730  # baby mode runs to 2 years (the WHO chart's range)
# Typical sleep for the age (National Sleep Foundation ranges), hours per day.
SLEEP_TYPICAL = ((91, (14, 17)), (365, (12, 15)), (730, (11, 14)))
GUIDE = "Guideline, not a diagnosis."
ESTIMATE_NOTE = "Estimates are averages of your own log, not medical advice."


def age_mode(birthday: str | None, today: date) -> str | None:
    """baby (under 2), toddler (2-12), teen (13-17), adult (18+); None if no birthday."""
    b = _date(birthday)
    if not b or b > today:
        return None
    days = (today - b).days
    if days < BABY_DAYS:
        return "baby"
    years = years_old(b, today)
    return "toddler" if years < 13 else "teen" if years < 18 else "adult"


def _date(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def years_old(b: date, today: date) -> int:
    return today.year - b.year - ((today.month, today.day) < (b.month, b.day))


def _bday_in_year(b: date, year: int) -> date:
    try:
        return b.replace(year=year)
    except ValueError:  # Feb 29
        return date(year, 2, 28)


def level_info(birthday: str | None, today: date) -> dict | None:
    """Level = completed months for a baby (30-day months), completed years after.
    XP bar = progress through the current level."""
    b = _date(birthday)
    if not b or b > today:
        return None
    days = (today - b).days
    if days < BABY_DAYS:
        lv, xp = days // 30, days % 30
        age = f"{days} day{'s' if days != 1 else ''} old" if days < 60 else f"{days // 30} months old"
        return {"level": lv, "xp": xp, "xp_max": 30, "xp_unit": "days",
                "next": f"Level {lv + 1} ({lv + 1} month{'s' if lv else ''})", "age_text": age, "age_days": days}
    yrs = years_old(b, today)
    last = _bday_in_year(b, today.year if (today.month, today.day) >= (b.month, b.day) else today.year - 1)
    nxt = _bday_in_year(b, last.year + 1)
    return {"level": yrs, "xp": (today - last).days, "xp_max": (nxt - last).days, "xp_unit": "days",
            "next": f"Level {yrs + 1} (birthday)", "age_text": f"{yrs} years old", "age_days": days}


def class_for(mode: str | None, days: int | None) -> str | None:
    if mode == "baby":
        return "Newborn" if (days or 0) < 28 else "Infant"
    return {"toddler": "Explorer", "teen": "Teen", "adult": "Adult"}.get(mode or "")


def _tz(user_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(auth_service.get_user_timezone(user_name))
    except Exception:
        return ZoneInfo("UTC")


def _clock(iso: str, tz: ZoneInfo) -> str:
    return datetime.fromisoformat(iso).astimezone(tz).strftime("%I:%M %p").lstrip("0")


def _n(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def _hm(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60} h {m % 60:02d} m" if m >= 60 else f"{m} m"


# -- baby ------------------------------------------------------------------------


def _is_household_baby(contact: dict, prof: dict) -> bool:
    return bool(prof.get("contact_id") and prof["contact_id"] == contact.get("id"))


def _entry_text(e: dict) -> tuple[str, str]:
    k = e.get("kind")
    if k == "feed":
        if e.get("side") == "bottle":
            return "🍼", f"Bottle{' ' + _n(e['oz']) + ' oz' if e.get('oz') else ''}"
        side = {"L": "left", "R": "right"}.get(e.get("side"), "")
        return "🍼", f"Fed {side}{' · ' + str(e['minutes']) + ' min' if e.get('minutes') else ''}".strip()
    if k == "diaper":
        return "🧷", f"Diaper, {e.get('diaper', '')}"
    if k == "sleep":
        if e.get("end_at"):
            mins = (datetime.fromisoformat(e["end_at"]) - datetime.fromisoformat(e["at"])).total_seconds() / 60
            return "😴", f"Slept {_hm(mins)}"
        return "😴", "Sleeping now"
    if k == "tummy":
        return "🤸", f"Tummy time {_n(e['minutes'])} min" if e.get("minutes") else "Tummy time"
    if k == "pump":
        return "🥛", f"Pumped{' ' + _n(e['oz']) + ' oz' if e.get('oz') else ''}"
    return "📝", (e.get("note") or "Note")[:60]


def _per_day_average(rows: list[dict], kind: str, tz: ZoneInfo, today: date) -> float | None:
    """Own average per FULL day over the last 7 days that have any entries."""
    counts: dict[date, int] = {}
    for e in rows:
        if e["kind"] != kind or e.get("hidden"):
            continue
        d = datetime.fromisoformat(e["at"]).astimezone(tz).date()
        if today - timedelta(days=7) <= d < today:
            counts[d] = counts.get(d, 0) + 1
    return round(sum(counts.values()) / len(counts), 1) if counts else None


def baby_sections(user: dict, contact: dict, now: datetime | None = None) -> dict:
    from module_packages.daily.backend import baby, baby_health, baby_profile, baby_growth

    prof = baby_profile.get()
    t = now or datetime.now(timezone.utc)
    tz = _tz(user["name"])
    today = t.astimezone(tz).date()
    s = baby.summary(user["name"], now=t)
    log = baby.list_entries(user["name"], limit=300)["entries"]
    days = (today - _date(prof.get("birth_date") or contact.get("birthday"))).days if (prof.get("birth_date") or contact.get("birthday")) else None

    stats = []
    avg_feed = _per_day_average(log, "feed", tz, today)
    avg_dia = _per_day_average(log, "diaper", tz, today)
    if s["feeds_today"] or avg_feed:
        stats.append({"key": "feeds", "icon": "🍼", "label": "Feeds", "value": str(s["feeds_today"]),
                      "target": avg_feed, "target_label": f"7-day average {avg_feed}" if avg_feed else None,
                      "frac": min(1.0, s["feeds_today"] / avg_feed) if avg_feed else None})
    if s["sleep_today_minutes"]:
        lo_hi = None
        for limit, rng in SLEEP_TYPICAL:
            if days is not None and days < limit:
                lo_hi = rng
                break
        stats.append({"key": "sleep", "icon": "😴", "label": "Sleep", "value": _hm(s["sleep_today_minutes"]),
                      "target_label": f"typical {lo_hi[0]}-{lo_hi[1]} h a day (guideline)" if lo_hi else None,
                      "frac": min(1.0, s["sleep_today_minutes"] / 60 / lo_hi[1]) if lo_hi else None})
    if s["diapers_today"]:
        stats.append({"key": "diapers", "icon": "🧷", "label": "Diapers", "value": f"{s['wet_today']} wet · {s['dirty_today']} dirty",
                      "target_label": f"7-day average {avg_dia}" if avg_dia else None,
                      "frac": min(1.0, s["diapers_today"] / avg_dia) if avg_dia else None})
    if s["tummy_today_minutes"]:
        stats.append({"key": "tummy", "icon": "🤸", "label": "Tummy time", "value": f"{s['tummy_today_minutes']} min",
                      "target_label": None, "frac": None})

    nf = s.get("next_feed")
    next_feed = ({"label": "Next feed", "estimate": True, "time": nf["local_time"], "avg_gap": _hm(nf["avg_gap_minutes"]),
                  "overdue": nf["overdue"], "note": ESTIMATE_NOTE} if nf else None)

    g = baby_health.growth()
    history = []
    for e in log[:6]:
        icon, text = _entry_text(e)
        history.append({"icon": icon, "time": _clock(e["at"], tz),
                        "date": e["local_time"][:10], "text": text})
    ov = baby_health.overview(t)
    fever = None
    if ov.get("under_3_months") is not False:  # young, or birth date not known yet: show the rule
        fever = {"title": "Doctor's rule: fever", "text": ov["rule"], "note": GUIDE}
    return {
        "stats_today": stats, "next_feed": next_feed, "history": history, "fever_rule": fever,
        "growth": {"available": bool(g["points"]) and bool(g["curves"]), "need": g.get("need", []), "points": g["points"],
                   "curves": {m: {str(p): v for p, v in c.items() if str(p) in ("3", "50", "97")} for m, c in g["curves"].items()},
                   "latest": g.get("latest", {}), "source": baby_growth.SOURCE},
        "sleeping": bool(s.get("sleeping")),
    }


# -- adult / kid / teen ------------------------------------------------------------


def habit_sections(user: dict, today: date) -> list[dict]:
    from module_packages.daily.backend import service as daily

    out = []
    for it in daily.list_chain(user["name"], today)["items"]:
        out.append({"id": it["id"], "label": it["label"], "streak": it["streak"], "today_done": it["today_done"],
                    "dots": [d["status"] for d in it["dots"]]})
    return out


def goal_sections(user: dict) -> list[dict]:
    from module_packages.goals.backend import service as goals
    from services.store.scoped import FAMILY_STORE

    out, seen = [], set()
    for store in (user["name"], FAMILY_STORE):
        try:
            rows = goals.list_goals(store)
        except Exception:
            continue
        for g in rows:
            if g.get("parent_id") or g.get("archived") or g["id"] in seen:
                continue
            seen.add(g["id"])
            try:
                pct = goals.compute_progress(store, g, user, rows)["pct"]
            except Exception:
                continue
            out.append({"id": g["id"], "title": g["title"], "pct": int(pct), "family": store == FAMILY_STORE,
                        "due": g.get("due_date")})
    return out[:8]


def history_sections(user: dict, tz: ZoneInfo, today: date) -> list[dict]:
    from services import task_service

    items = []
    try:
        for t in task_service.list_tasks(user["name"]):
            if t.get("completed_at") and t.get("type") != "recurring":
                items.append((t["completed_at"], t["title"]))
    except Exception:
        pass
    try:
        from module_packages.daily.backend import service as daily
        for it in daily.list_chain(user["name"], today)["items"]:
            for d in it["dots"][-3:]:
                if d["status"] == "yes":
                    items.append((d["date"] + "T12:00:00", it["label"]))
    except Exception:
        pass
    items.sort(reverse=True)
    out = []
    for iso, text in items[:6]:
        d = iso[:10]
        when = "today" if d == today.isoformat() else "yesterday" if d == (today - timedelta(days=1)).isoformat() else d
        out.append({"icon": "✔", "text": text, "when": when})
    return out


def health_sections(contact: dict) -> list[dict]:
    out = []
    if contact.get("weight_kg"):
        out.append({"label": "Weight", "value": f"{round(contact['weight_kg'] * 2.20462, 1)} lb"})
    if contact.get("height_cm"):
        inch = contact["height_cm"] / 2.54
        out.append({"label": "Height", "value": f"{int(inch // 12)} ft {round(inch % 12)} in"})
    return out


# -- the whole panel -----------------------------------------------------------------


def build(user: dict, now: datetime | None = None) -> dict:
    t = now or datetime.now(timezone.utc)
    tz = _tz(user["name"])
    today = t.astimezone(tz).date()
    contact = contacts_service.get_self_contact(user["name"], create_if_missing=True)
    annotated = contacts_service.annotate(contact, contacts_service.POOL_HOUSEHOLD, user["name"], "edit")

    birthday = contact.get("birthday")
    is_baby = False
    try:
        from module_packages.daily.backend import baby_profile

        prof = baby_profile.get()
        is_baby = _is_household_baby(contact, prof)
        if is_baby and not birthday:
            birthday = prof.get("birth_date")
    except Exception:
        prof = {}
    mode = age_mode(birthday, today) or "adult"
    lv = level_info(birthday, today)

    out = {
        "mode": mode,
        "mode_label": {"baby": "Newborn mode" if lv and lv["age_days"] < 28 else "Baby mode", "toddler": "Kid mode" if lv and lv["level"] >= 5 else "Toddler mode",
                       "teen": "Teen mode", "adult": "Adult mode"}[mode] if lv else "Adult mode",
        "name": contact.get("name") or user["name"],
        "birthday": birthday,
        "level": lv,
        "class": class_for(mode, lv["age_days"] if lv else None) if lv else None,
        "photo": bool(contact.get("photo_ext")),
        "contact": annotated,  # every profile field, untouched: shown under "All details"
        "sections": [],
        "disclaimer": "Predictions are estimates; medical lines are guidelines, not a diagnosis.",
    }
    if mode == "baby" and is_baby:
        b = baby_sections(user, contact, t)
        out["baby"] = b
        out["sections"] = ["stats_today", "next_feed", "growth", "history", "fever_rule"]
    elif mode == "baby":
        out["sections"] = []  # a baby-age person who isn't the household baby: level and All details only
    else:
        habits = habit_sections(user, today)
        goals = goal_sections(user)
        hist = history_sections(user, tz, today)
        health = health_sections(contact)
        out.update({"habits": habits, "goals": goals, "history": hist, "health": health})
        out["sections"] = [k for k, v in (("habits", habits), ("health", health), ("goals", goals), ("history", hist)) if v]
    return out
