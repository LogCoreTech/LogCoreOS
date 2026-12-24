"""AI / MCP tools for the Today screen. Everything the screen shows can be read
and changed here: the daily chain, the focus, the seven areas, the 2-minute
list and the settings. Reads are grantable with Today -> read; writes need
Today -> write. Same shape as the Calendar module's agent_tools.py."""

from module_packages.daily.backend import service

_DATE = {"type": "string", "description": "YYYY-MM-DD (default: today)"}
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
]
READ_TOOLS = [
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
