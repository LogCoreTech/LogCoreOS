"""AI / MCP tools for the Today screen. Everything the screen shows can be read
and changed here: the daily chain, the focus, the seven areas, the 2-minute
list and the settings. Reads are grantable with Today -> read; writes need
Today -> write. Same shape as the Calendar module's agent_tools.py."""

from module_packages.daily.backend import baby, baby_profile, service

_DATE = {"type": "string", "description": "YYYY-MM-DD (default: today)"}
_PROFILE = {
    "name": {"type": "string"}, "birth_date": {"type": "string", "description": "YYYY-MM-DD"},
    "birth_time": {"type": "string", "description": "e.g. 3:42 AM"}, "place": {"type": "string"},
    "hospital": {"type": "string"}, "pediatrician": {"type": "string"},
    "delivery_type": {"type": "string"}, "blood_type": {"type": "string", "description": "A+, O-, ..."},
    "birth_weight_oz": {"type": "number", "description": "ounces (7 lb 4 oz = 116)"},
    "length_in": {"type": "number"}, "head_circumference_in": {"type": "number"},
    "apgar_1": {"type": "number"}, "apgar_5": {"type": "number"}, "notes": {"type": "string"},
}
_NONE = {"type": "object", "properties": {}, "required": []}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


TOOL_SCHEMAS = [
    {
        "name": "get_today",
        "description": (
            "The whole Today screen in one read: date, days to the baby, the right-now focus, "
            "the daily chain with streaks and 14-day dots, the next 3 tasks, the 7 areas and "
            "the 2-minute list."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "list_chain",
        "description": (
            "The daily chain (default items: Workout, Family prayer 8 PM). Rule: never two days "
            "in a row missed. One miss is forgiven; a second miss in a row resets the streak to "
            "0. Returns per item: streak, today_done, at_risk (yesterday missed, so today must "
            "be done) and the last 14 days as dots (yes / missed / today / none)."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "check_off_chain",
        "description": "Mark a chain item done for a day (default today). item = its name, e.g. 'Workout'.",
        "input_schema": _obj({"item": {"type": "string"}, "date": _DATE}, ["item"]),
    },
    {
        "name": "uncheck_chain",
        "description": "Undo a chain check-off for a day (default today).",
        "input_schema": _obj({"item": {"type": "string"}, "date": _DATE}, ["item"]),
    },
    {
        "name": "get_focus",
        "description": "The single 'Right now' focus card (title + short note), or null when none is open.",
        "input_schema": _NONE,
    },
    {
        "name": "set_focus",
        "description": (
            "Set the one 'Right now' thing: a short title and a short note. Replaces the "
            "current focus."
        ),
        "input_schema": _obj({"title": {"type": "string"}, "note": {"type": "string"}}, ["title"]),
    },
    {
        "name": "complete_focus",
        "description": (
            "Mark the current focus done (the DONE button). If its title is a chain item, "
            "that item is checked off today too."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "list_areas",
        "description": (
            "The seven life areas (default Faith, Husband, Dad, Body, Mind, LogCore, Friends): "
            "last-touched date and note, days since, open tasks (tasks whose category or tag "
            "is the area name), this week's 7 dots, and a warning like 'nothing in 9 days'."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "touch_area",
        "description": "Log that you spent time on a life area (optional short note, date default today).",
        "input_schema": _obj(
            {"area": {"type": "string"}, "note": {"type": "string"}, "date": _DATE}, ["area"]
        ),
    },
    {
        "name": "list_two_minute",
        "description": "The '2 minutes' list: small quick actions for when there is almost no time.",
        "input_schema": _NONE,
    },
    {
        "name": "add_two_minute",
        "description": "Add a quick action to the 2-minute list.",
        "input_schema": _obj({"text": {"type": "string"}}, ["text"]),
    },
    {
        "name": "remove_two_minute",
        "description": "Remove a quick action from the 2-minute list (by its id or exact text).",
        "input_schema": _obj({"id": {"type": "string"}}, ["id"]),
    },
    {
        "name": "get_today_settings",
        "description": "Today screen settings: baby due date, chain items and the area names.",
        "input_schema": _NONE,
    },
    {
        "name": "set_today_settings",
        "description": (
            "Change Today settings. baby_due (YYYY-MM-DD) drives the days-to-baby tile. "
            "chain_items = the whole list [{label, time?}] (history of kept items stays). "
            "areas = the whole list of area names."
        ),
        "input_schema": _obj(
            {
                "baby_due": {"type": "string"},
                "clear_baby_due": {"type": "boolean"},
                "chain_items": {"type": "array", "items": {"type": "object"}},
                "areas": {"type": "array", "items": {"type": "string"}},
            }
        ),
    },
    {
        "name": "add_baby_entry",
        "description": (
            "Log something about the baby (shared by the whole family; records who logged it). "
            "kind = feed (needs side: L, R or bottle; optional minutes or oz), diaper (needs "
            "diaper: wet, dirty or both), sleep (start at; optional end_at, else the baby is "
            "asleep until stopped) or note (needs note). `at` = when it happened, e.g. '3:10 AM' "
            "(today, or yesterday if that is still ahead) or '2026-12-25T03:10'; default now. "
            "'Fed at 3:10 left 15 min' = kind feed, side L, minutes 15, at '3:10 AM'."
        ),
        "input_schema": _obj(
            {
                "kind": {"type": "string", "enum": ["feed", "sleep", "diaper", "note"]},
                "at": {"type": "string"},
                "side": {"type": "string", "enum": ["L", "R", "bottle"]},
                "minutes": {"type": "number"},
                "oz": {"type": "number"},
                "diaper": {"type": "string", "enum": ["wet", "dirty", "both"]},
                "end_at": {"type": "string"},
                "note": {"type": "string"},
            },
            ["kind"],
        ),
    },
    {
        "name": "stop_baby_sleep",
        "description": "Sleep button: ends the baby's open sleep, or starts one if the baby is awake.",
        "input_schema": _NONE,
    },
    {
        "name": "list_baby_entries",
        "description": "Baby log entries, newest first (feeds, sleep, diapers, notes). Optional date YYYY-MM-DD, limit, include_hidden.",
        "input_schema": _obj(
            {"date": _DATE, "limit": {"type": "integer"}, "include_hidden": {"type": "boolean"}}
        ),
    },
    {
        "name": "baby_summary",
        "description": (
            "The baby card in one read: time since the last feed and which side (and the side to "
            "use next), last diaper, sleep so far today, whether the baby is asleep now, feeds "
            "and diapers today, and 'next feed around' from the average gap between feeds."
        ),
        "input_schema": _NONE,
    },
    {
        "name": "hide_baby_entry",
        "description": "Hide a wrong baby log entry by id (nothing is deleted); restore=true brings it back.",
        "input_schema": _obj({"id": {"type": "string"}, "restore": {"type": "boolean"}}, ["id"]),
    },
    {
        "name": "log_feed",
        "description": "Log a baby feed. side L or R (breast, with minutes) or bottle (with oz and milk breastmilk or formula).",
        "input_schema": _obj({"side": {"type": "string", "enum": ["L", "R", "bottle"]}, "minutes": {"type": "number"}, "oz": {"type": "number"}, "milk": {"type": "string", "enum": ["breastmilk", "formula"]}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}, "note": {"type": "string"}}, ["side"]),
    },
    {
        "name": "log_pump",
        "description": "Log a pumping session: oz, side L, R or both, optional minutes.",
        "input_schema": _obj({"oz": {"type": "number"}, "side": {"type": "string", "enum": ["L", "R", "both"]}, "minutes": {"type": "number"}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}}),
    },
    {
        "name": "log_diaper",
        "description": "Log a diaper: wet, dirty or both; note = color or anything to remember.",
        "input_schema": _obj({"diaper": {"type": "string", "enum": ["wet", "dirty", "both"]}, "note": {"type": "string"}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}}, ["diaper"]),
    },
    {
        "name": "log_sleep",
        "description": "Baby sleep. With start (at) and end_at it logs a finished sleep; with neither it presses the Sleep button (starts, or stops the open sleep).",
        "input_schema": _obj({"at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}, "end_at": {"type": "string"}}),
    },
    {
        "name": "log_tummy_time",
        "description": "Log tummy time in minutes.",
        "input_schema": _obj({"minutes": {"type": "number"}, "at": {"type":"string","description":"When it happened, e.g. 3:10 AM or 2026-12-25T03:10; default now"}}, ["minutes"]),
    },
    {
        "name": "get_baby_today",
        "description": "The baby today: time since last feed, next feed estimate, last diaper, wet/dirty counts, sleep total, pumped oz, tummy minutes.",
        "input_schema": _NONE,
    },
    {
        "name": "get_baby_log",
        "description": "Baby log entries, newest first. Optional date YYYY-MM-DD, limit, include_hidden.",
        "input_schema": _obj({"date": _DATE, "limit": {"type": "integer"}, "include_hidden": {"type": "boolean"}}),
    },
    {
        "name": "edit_baby_entry",
        "description": "Fix a baby log entry by id: at, end_at, side, minutes, oz, milk, diaper or note.",
        "input_schema": _obj({"id": {"type": "string"}, "at": {"type": "string"}, "end_at": {"type": "string"}, "side": {"type": "string"}, "minutes": {"type": "number"}, "oz": {"type": "number"}, "milk": {"type": "string"}, "diaper": {"type": "string"}, "note": {"type": "string"}}, ["id"]),
    },
    {
        "name": "get_baby_profile",
        "description": "The baby's profile and birth record (blank fields are empty), and the Contacts record id.",
        "input_schema": _NONE,
    },
    {
        "name": "update_baby_profile",
        "description": "Change the baby's profile fields (only the ones given). Plain facts only.",
        "input_schema": _obj(_PROFILE),
    },
    {
        "name": "create_birth_record",
        "description": "Create the birth record and the baby's person in Contacts (name, birth_date, birth_time, place, weight, length, head, APGAR, blood type, delivery type, pediatrician, hospital, notes; any may be blank). Refuses if one exists.",
        "input_schema": _obj(_PROFILE),
    },
]
READ_TOOLS = [
    "get_baby_today",
    "get_baby_log",
    "get_baby_profile",
    "baby_summary",
    "list_baby_entries",
    "get_today",
    "list_chain",
    "get_focus",
    "list_areas",
    "list_two_minute",
    "get_today_settings",
]


def execute(name: str, inputs: dict, user: dict):
    u = user["name"]
    i = inputs or {}
    handlers = {
        "get_today": lambda: service.get_today(u),
        "list_chain": lambda: service.list_chain(u),
        "check_off_chain": lambda: service.check_off(u, i.get("item"), i.get("date")),
        "uncheck_chain": lambda: service.uncheck(u, i.get("item"), i.get("date")),
        "get_focus": lambda: service.get_focus(u),
        "set_focus": lambda: service.set_focus(u, i.get("title"), i.get("note") or ""),
        "complete_focus": lambda: service.complete_focus(u),
        "list_areas": lambda: service.list_areas(u),
        "touch_area": lambda: service.touch_area(u, i.get("area"), i.get("note") or "", i.get("date")),
        "list_two_minute": lambda: {"items": service.list_two_min(u)},
        "add_two_minute": lambda: {"items": service.add_two_min(u, i.get("text"))},
        "remove_two_minute": lambda: {"items": service.remove_two_min(u, i.get("id"))},
        "add_baby_entry": lambda: baby.add_entry(
            user, i.get("kind"), at=i.get("at"), side=i.get("side"), minutes=i.get("minutes"),
            oz=i.get("oz"), diaper=i.get("diaper"), end_at=i.get("end_at"), note=i.get("note") or "",
        ),
        "stop_baby_sleep": lambda: baby.sleep_toggle(user),
        "list_baby_entries": lambda: baby.list_entries(
            u, i.get("date"), i.get("limit") or 50, bool(i.get("include_hidden"))
        ),
        "baby_summary": lambda: baby.card(user),
        "hide_baby_entry": lambda: baby.set_hidden(user, i.get("id"), not i.get("restore")),
        "log_feed": lambda: baby.add_entry(user, "feed", at=i.get("at"), side=i.get("side"), minutes=i.get("minutes"), oz=i.get("oz"), milk=i.get("milk"), note=i.get("note") or ""),
        "log_pump": lambda: baby.add_entry(user, "pump", at=i.get("at"), side=i.get("side") or "both", oz=i.get("oz"), minutes=i.get("minutes")),
        "log_diaper": lambda: baby.add_entry(user, "diaper", at=i.get("at"), diaper=i.get("diaper"), note=i.get("note") or ""),
        "log_sleep": lambda: baby.add_entry(user, "sleep", at=i["at"], end_at=i.get("end_at")) if i.get("at") else baby.sleep_toggle(user),
        "log_tummy_time": lambda: baby.add_entry(user, "tummy", at=i.get("at"), minutes=i.get("minutes")),
        "get_baby_today": lambda: baby.card(user),
        "get_baby_log": lambda: baby.list_entries(u, i.get("date"), i.get("limit") or 50, bool(i.get("include_hidden"))),
        "edit_baby_entry": lambda: baby.edit_entry(user, i.get("id"), **{k: v for k, v in i.items() if k != "id"}),
        "get_baby_profile": lambda: baby_profile.get(),
        "update_baby_profile": lambda: baby_profile.update(user, i),
        "create_birth_record": lambda: baby_profile.create_birth_record(user, i),
        "get_today_settings": lambda: service.get_settings(u),
        "set_today_settings": lambda: service.set_settings(
            u,
            baby_due=i.get("baby_due"),
            clear_baby_due=bool(i.get("clear_baby_due")),
            chain_items=i.get("chain_items"),
            areas=i.get("areas"),
        ),
    }
    handler = handlers.get(name)
    if handler is None:
        return None
    try:
        return handler()
    except (ValueError, TypeError) as exc:
        return {"error": str(exc)}
