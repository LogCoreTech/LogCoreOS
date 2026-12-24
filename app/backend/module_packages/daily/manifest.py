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
    version="1.0.0",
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
    ],
    read_only_agent_tools=[
        "get_today",
        "list_chain",
        "get_focus",
        "list_areas",
        "list_two_minute",
        "get_today_settings",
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
            "The days-to-baby tile counts down to the due date set in Today settings.",
        ],
        "tips": [],
        "modules": ["daily"],
    },
)
