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
ESTIMATE_NOTE = "Last feed plus your feeding interval (change it on the baby profile). Not medical advice."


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


def age_short(birthday: str | None, today: date) -> str | None:
    """Plain short age for the badge: "10 days", "3 mo", "1 yr", "29 yrs"."""
    b = _date(birthday)
    if not b or b > today:
        return None
    days = (today - b).days
    if days < 60:
        return f"{days} day{'s' if days != 1 else ''}"
    if days < 365:
        return f"{days // 30} mo"
    yrs = years_old(b, today)
    return f"{yrs} yr{'s' if yrs != 1 else ''}"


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
                "next": f"Level {lv + 1} ({lv + 1} month{'s' if lv else ''})", "age_text": age, "age_short": age_short(birthday, today), "age_days": days}
    yrs = years_old(b, today)
    last = _bday_in_year(b, today.year if (today.month, today.day) >= (b.month, b.day) else today.year - 1)
    nxt = _bday_in_year(b, last.year + 1)
    return {"level": yrs, "xp": (today - last).days, "xp_max": (nxt - last).days, "xp_unit": "days",
            "next": f"Level {yrs + 1} (birthday)", "age_text": f"{yrs} years old", "age_short": age_short(birthday, today), "age_days": days}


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


def _ord(n: int) -> str:
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _hm(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60} h {m % 60:02d} m" if m >= 60 else f"{m} m"


# -- baby ------------------------------------------------------------------------


def _is_household_baby(contact: dict, prof: dict) -> bool:
    return bool(prof.get("contact_id") and prof["contact_id"] == contact.get("id"))


def _entry_text(e: dict) -> tuple[str, str]:
    k = e.get("kind")
    if k == "feed":
        from module_packages.daily.backend.baby import feed_label

        return "🍼", feed_label(e)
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
        if e["kind"] != kind or e.get("hidden") or e.get("attempt"):  # an attempt (didn't latch / refused) is not a feed
            continue
        d = datetime.fromisoformat(e["at"]).astimezone(tz).date()
        if today - timedelta(days=7) <= d < today:
            counts[d] = counts.get(d, 0) + 1
    return round(sum(counts.values()) / len(counts), 1) if counts else None


def _sleep_by_day(rows: list[dict], tz: ZoneInfo, today: date, now: datetime, n: int = 7) -> list[dict]:
    """Minutes slept per local day for the last n days (today included), each sleep
    clipped to the day; an open sleep runs to now. Days with no sleep logged stay 0."""
    out = []
    for i in range(n - 1, -1, -1):
        d = today - timedelta(days=i)
        lo = datetime.combine(d, datetime.min.time(), tzinfo=tz)
        hi = lo + timedelta(days=1)
        mins = 0.0
        for e in rows:
            if e["kind"] != "sleep" or e.get("hidden"):
                continue
            a = datetime.fromisoformat(e["at"])
            b = datetime.fromisoformat(e["end_at"]) if e.get("end_at") else now
            s, t = max(a, lo), min(b, hi, now)
            if t > s:
                mins += (t - s).total_seconds() / 60
        out.append({"date": d.isoformat(), "minutes": round(mins)})
    return out


def _oz_text(oz: float) -> str:
    lb, o = divmod(round(oz), 16)
    return f"{lb} lb {o} oz"


def _growth_stats(g: dict) -> tuple[list[dict], str | None]:
    """Latest weight/length/head as bar rows (bar = WHO percentile) and the
    'X at birth -> Y now' line. Only what was measured."""
    rows = []
    latest = g.get("latest", {})
    w = latest.get("weight_kg")
    if w:
        rows.append({"key": "weight", "icon": "⚖", "label": "Weight", "value": _oz_text(w["value"] * 35.274), "pct": w.get("percentile")})
    ln = latest.get("length_cm")
    if ln:
        rows.append({"key": "length", "icon": "📏", "label": "Length", "value": f"{ln['value'] / 2.54:.1f} in", "pct": ln.get("percentile")})
    h = latest.get("head_cm")
    if h:
        rows.append({"key": "head", "icon": "🧠", "label": "Head", "value": f"{h['value'] / 2.54:.1f} in", "pct": h.get("percentile")})
    for r in rows:
        r["frac"] = r["pct"] / 100 if r.get("pct") is not None else None
    line = None
    pts = [p for p in g.get("points", []) if p.get("weight_kg")]
    if len(pts) > 1 and pts[0].get("id") == "birth":
        line = f"{_oz_text(pts[0]['weight_kg'] * 35.274)} at birth → {_oz_text(pts[-1]['weight_kg'] * 35.274)} now"
    return rows, line


def _ago_days(d: date, today: date) -> str:
    n = (d - today).days
    return "today" if n == 0 else f"in {n} day{'s' if n != 1 else ''}" if n > 0 else f"{-n} day{'s' if n != -1 else ''} ago"


def _vaccines_and_visits(t: datetime, tz: ZoneInfo, today: date) -> dict | None:
    from module_packages.daily.backend import baby_health

    sched = baby_health.vaccine_schedule(today)["items"]
    open_ = [i for i in sched if i["status"] != "done" and i.get("due")]
    nxt = None
    if open_:
        first = min(open_, key=lambda i: (i["status"] == "upcoming", i["due"]))
        d = date.fromisoformat(first["due"])
        same = [i for i in open_ if i["due"] == first["due"]]
        label = f"{first['from_months']}-month shots" if first["from_months"] else first["vaccine"]
        days = (d - today).days
        nxt = {"label": label, "count": len(same), "due": first["due"], "status": first["status"] if days <= 0 else "upcoming",
               "when": "due now" if days <= 0 else _ago_days(d, today),
               "frac": 1.0 if days <= 0 else max(0.05, min(1.0, 1 - days / 90))}
    done = sorted((i for i in sched if i["status"] == "done"), key=lambda i: i["done_on"], reverse=True)[:2]
    ov = baby_health.overview(t)
    visits = []
    for a in ov["appointments"]:
        when = datetime.fromisoformat(a["at"].replace("Z", "+00:00"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if when >= t and not a.get("done"):
            visits.append((when, a))
    visits = [{"title": a.get("title") or "Appointment", "when": w.astimezone(tz).strftime("%a %b %d, %I:%M %p").replace(" 0", " ")}
              for w, a in sorted(visits, key=lambda x: x[0])[:3]]
    if not (nxt or done or visits):
        return None
    return {"next": nxt, "visits": visits,
            "done": [{"text": f"{i['vaccine']} {i['dose']}".split(" (")[0], "on": i["done_on"]} for i in done]}


def baby_sections(user: dict, contact: dict, now: datetime | None = None) -> dict:
    from module_packages.daily.backend import baby, baby_health, baby_profile, baby_growth

    prof = baby_profile.get()
    t = now or datetime.now(timezone.utc)
    tz = _tz(user["name"])
    today = t.astimezone(tz).date()
    s = baby.summary(user["name"], now=t)
    log = baby.list_entries(user["name"], limit=300)["entries"]
    bd = _date(prof.get("birth_date"))  # ONE birth date for the baby: the profile's
    days = (today - bd).days if bd else None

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
    next_feed = ({"label": "Next feed", "estimate": False, "time": nf["local_time"], "interval": _hm(nf["interval_minutes"]),
                  "avg_gap": _hm(nf["avg_gap_minutes"]) if nf.get("avg_gap_minutes") else None,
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
    growth_rows, birth_line = _growth_stats(g)
    typical = None
    for limit, rng in SLEEP_TYPICAL:
        if days is not None and days < limit:
            typical = rng
            break
    rings = []
    by = {x["key"]: x for x in stats}
    if "feeds" in by:
        f = by["feeds"]
        rings.append({"key": "feeds", "value": f["value"] + (f"/{round(f['target'])}" if f.get("target") else ""), "label": "Feeds", "sub": "today", "frac": f.get("frac") or 0})
    if "sleep" in by:
        hi = typical[1] if typical else None
        rings.append({"key": "sleep", "value": f"{s['sleep_today_minutes'] / 60:.0f}h", "label": "Sleep",
                      "sub": f"of ~{hi} h" if hi else "today", "frac": by["sleep"].get("frac") or 0})
    if "diapers" in by:
        rings.append({"key": "diapers", "value": str(s["diapers_today"]), "label": "Diapers",
                      "sub": f"{s['wet_today']} wet · {s['dirty_today']} dirty", "frac": by["diapers"].get("frac") or 0})
    wp = (g.get("latest", {}).get("weight_kg") or {}).get("percentile")
    if wp is not None:
        n = round(wp)
        rings.append({"key": "weight", "value": f"{n}{_ord(n)}", "label": "Weight", "sub": "percentile", "frac": wp / 100, "tone": "green"})
    sleep_days = _sleep_by_day(log, tz, today, t)
    ov_ms = ov.get("milestones", [])
    milestones = [{"title": m["title"], "on": m["on"], "age": (_date(m["on"]) - _date(prof["birth_date"])).days if _date(prof.get("birth_date")) and _date(m["on"]) else None}
                  for m in ov_ms[:6]]
    return {
        "rings": rings, "growth_stats": growth_rows, "birth_line": birth_line,
        "sleep_trend": sleep_days if any(d["minutes"] for d in sleep_days) else [], "sleep_typical_hi": typical[1] if typical else None,
        "milestones": milestones, "care": _vaccines_and_visits(t, tz, today),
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


def health_rings(h: dict | None) -> list[dict]:
    """Sleep, steps and heart-rate rings from the readings the watch sent (health
    module). Only the ones that have data: nothing is invented."""
    if not h or not h.get("has_data"):
        return []
    rings = []
    if h.get("sleep_minutes_last_night"):
        m = h["sleep_minutes_last_night"]
        rings.append({"key": "sleep", "value": f"{m / 60:.1f}h", "label": "Sleep", "sub": "last night, goal 8 h", "frac": min(1.0, m / 480),
                      "source": "health"})
    if h.get("steps_today") is not None:
        n = h["steps_today"]
        rings.append({"key": "steps", "value": f"{n:,}", "label": "Steps", "sub": "today, goal 10,000", "frac": min(1.0, n / 10000), "tone": "green",
                      "source": "health"})
    bpm, sub = (h["resting_hr"], "resting bpm") if h.get("resting_hr") else (
        (h["heart_rate_avg_today"], "avg bpm today") if h.get("heart_rate_avg_today") else (None, None))
    if bpm is None and h.get("heart_rate_latest"):
        bpm, sub = h["heart_rate_latest"]["value"], "latest bpm"
    if bpm is not None:
        rings.append({"key": "heart", "value": str(bpm), "label": "Heart rate", "sub": sub, "frac": min(1.0, bpm / 120), "source": "health"})
    return rings


def adult_rings(habits: list[dict], goals: list[dict], lv: dict | None, health: dict | None = None) -> list[dict]:
    """Rings from data that exists. Watch readings (sleep, steps, heart rate) come
    first; the habit-streak rings are only the fallback when there are no readings.
    Then average goal progress and days to the next level, four rings at most."""
    rings = health_rings(health)
    if not rings:
        ranked = sorted(habits, key=lambda h: (not any(w in h["label"].lower() for w in ("workout", "exercise", "gym", "run")), -h["streak"]))
        for h in ranked[:2]:
            n = h["streak"]
            rings.append({"key": f"habit-{h['id']}", "value": f"{n}🔥" if n else "0", "label": h["label"], "sub": "day streak",
                          "frac": min(1.0, n / len(h["dots"])) if h["dots"] else 0})
    if goals:
        avg = round(sum(g["pct"] for g in goals) / len(goals))
        rings.append({"key": "goals", "value": f"{avg}%", "label": "Goals", "sub": "average progress", "frac": avg / 100})
    if lv:
        left = lv["xp_max"] - lv["xp"]
        rings.append({"key": "level", "value": str(left), "label": "Days", "sub": "to next birthday" if "birthday" in lv["next"] else "to next month",
                      "frac": lv["xp"] / lv["xp_max"], "tone": "green"})
    return rings[:4]


def _health_summary(user_name: str, now: datetime) -> dict | None:
    try:
        from module_packages.health.backend import store

        return store.summary(user_name, now=now, days=1)
    except Exception:  # health module missing or off: the panel still works
        return None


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
        if is_baby and prof.get("birth_date"):
            birthday = prof["birth_date"]  # ONE birth date for the baby: the profile's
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
        out.update({"habits": habits, "goals": goals, "history": hist, "health": health,
                    "rings": adult_rings(habits, goals, lv, _health_summary(user["name"], t))})
        out["sections"] = [k for k, v in (("habits", habits), ("health", health), ("goals", goals), ("history", hist)) if v]
    return out
