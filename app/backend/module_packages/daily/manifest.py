"""Today module manifest: the home screen. A date, days to the baby, one
"right now" focus, the daily chain (never two days in a row missed), the next
3 tasks, seven life areas and a 2-minute list. Owns no tables: one JSON value
per person in user_kv (see backend/service.py). Everything is readable and
writable through the AI / MCP tools in backend/agent_tools.py first; the
screen is a second way to the same service.

Always on (uninstallable): it is the home screen."""

from module_registry import ModuleManifest


def _get_router():
    from module_packages.daily.backend.router import router

    return router


MODULE = ModuleManifest(
    id="daily",
    display_name="Today",
    description="One calm home screen: what to do right now, the daily chain, your next 3 tasks and the seven areas of life.",
    icon="☀️",
    version="1.3.0",
    router_prefix="/api/v1/daily",
    router_tags=["daily"],
    get_router=_get_router,
    owned_brain_paths=[],
    owned_agent_tools=[
        "get_today",
        "list_chain",
        "check_off_chain",
        "uncheck_chain",
        "get_focus",
        "set_focus",
        "complete_focus",
        "list_areas",
        "touch_area",
        "list_two_minute",
        "add_two_minute",
        "remove_two_minute",
        "get_today_settings",
        "set_today_settings",
        "add_baby_entry",
        "stop_baby_sleep",
        "list_baby_entries",
        "baby_summary",
        "hide_baby_entry",
        "log_feed",
        "log_pump",
        "log_diaper",
        "log_sleep",
        "log_tummy_time",
        "get_baby_today",
        "get_baby_log",
        "edit_baby_entry",
        "get_baby_profile",
        "update_baby_profile",
        "create_birth_record",
        "log_temperature",
        "log_baby_weight",
        "log_baby_measurement",
        "log_jaundice",
        "log_medicine",
        "log_vitamin_d",
        "log_symptom",
        "get_baby_health",
        "get_baby_growth",
        "add_baby_appointment",
        "edit_baby_health_record",
        "get_baby_health_log",
        "hide_baby_health_record",
        "get_baby_vaccines",
        "mark_baby_vaccine_done",
        "add_baby_milestone",
        "log_baby_lab",
        "log_baby_screen",
        "set_baby_birth_record",
        "get_baby_birth_record",
        "log_baby_procedure",
        "log_baby_body_event",
        "log_baby_allergy",
        "get_baby_timeline",
    ],
    read_only_agent_tools=[
        "get_today",
        "list_chain",
        "get_focus",
        "list_areas",
        "list_two_minute",
        "get_today_settings",
        "baby_summary",
        "list_baby_entries",
        "get_baby_today",
        "get_baby_log",
        "get_baby_profile",
        "get_baby_health",
        "get_baby_growth",
        "get_baby_health_log",
        "get_baby_vaccines",
        "get_baby_birth_record",
        "get_baby_timeline",
    ],
    uninstallable=True,
    help_section={
        "id": "daily",
        "icon": "☀️",
        "title": "Today",
        "blurb": "Your home screen: the one thing to do right now, a daily chain, your next 3 tasks and seven areas of life.",
        "howto": [
            "Right now is one card with one thing and a DONE button. Your AI sets it for you, or you can set it by hand.",
            "The chain is a short daily list (Workout, Family prayer). The rule: never two days in a row missed. One miss is forgiven; a second one in a row starts the count over. Tap a day's circle to check it off.",
            "The 7 areas (Faith, Husband, Dad, Body, Mind, LogCore, Friends) show when each was last touched and warn when one has been quiet for a week.",
            "The 2-minute list holds small things for when there is almost no time.",
            "The Baby card shows time since the last feed and side, the last diaper, sleep so far today and when the next feed is likely. One tap logs Feed L / Feed R / Bottle / Wet / Dirty / Sleep. Pump, Tummy 5 min and Log with details add pumping, tummy time, bottle milk type and notes; Baby profile holds the birth record (all fields optional) and makes the baby a person in Contacts. The whole family sees and adds to the same log; a wrong entry can be hidden and restored.",
            "The days-to-baby tile counts down to the due date set in Today settings.",
        ],
        "tips": [],
        "modules": ["daily"],
    },
)
