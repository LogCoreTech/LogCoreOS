"""Calendar module manifest. Deliberately narrow move, same shape as
Automations: id/directory/routes/every internal name stay "calendar" — no
rename requested. See module_registry.py for the ModuleManifest contract
and docs/MEMORY.md's 2026-08-25 entry for the full design, including why
services/events_service.py and routers/_event_models.py both stay in
core — routers/shared.py (Household) imports them
directly for its own pool calendar, confirmed independent of this
module's own install state (require_module("household"), never
require_module("calendar"))."""

from pathlib import Path

from module_registry import ModuleManifest, SearchProviderSpec, search_match


def _get_router():
    from module_packages.calendar.backend.router import router

    return router


def _search_calendar(query: str, tags: list[str], user: dict) -> list[dict]:
    from services import events_service

    results = []
    for e in events_service.list_events(user["name"]):
        own_tags = e.get("tags") or []
        haystack = " ".join(filter(None, [e.get("title"), e.get("notes")]))
        if search_match(query, tags, haystack, own_tags):
            results.append(
                {
                    "title": e["title"],
                    "snippet": e.get("notes"),
                    "tags": own_tags,
                    "record_id": e["id"],
                    "start_date": e.get("start_date"),
                    "end_date": e.get("end_date"),
                }
            )
    return results


def m020_backfill_calendar_installed_from_existing_data(brain: Path) -> None:
    """Every instance that existed before this migration shipped had
    calendar permanently on — mark it installed so upgrading never silently
    takes the feature away. Journal, Calendar, Notes, and Goals joined the
    fresh-install default baseline (2026-09-04 UX Polish Batch, item #12) —
    unlike the other optional modules, this migration no longer skips on a
    genuinely fresh instance (no `_system/features.json` yet); it runs
    unconditionally, once, on any instance, fresh or upgrading. See
    docs/MEMORY.md's 2026-09-04 entry for the full rationale."""
    from migrations import legacy
    from services.file_service import brain_path

    if brain != brain_path():
        return  # test/alternate brain root — mod_store_service always reads the live one

    legacy.mark_installed(brain, "calendar", by="migration:m020")


def _on_new_user(brain: Path, user_name: str) -> None:
    """2026-09-04 UX Polish Batch item #11 — one seeded example event per new
    user, prefixed "Example: " so it's obviously safe to delete."""
    from services.seed_data_service import seed_calendar_event

    seed_calendar_event(user_name)


MODULE = ModuleManifest(
    id="calendar",
    display_name="Calendar",
    description="A month view of your world: events you create plus any tasks that have a due date, all on one grid.",
    icon="📅",  # matches constants.js's existing nav icon
    version="1.2.0",  # 1.2.0 (2027-01-01): Busy blocks
    router_prefix="/api/v1/calendar",
    router_tags=["calendar"],
    get_router=_get_router,
    on_new_user=_on_new_user,
    owned_brain_paths=["Calendar"],
    # Time blocks + events for AI apps (2026-12-12). Reads are grantable over
    # MCP with Calendar → read; the writes need Calendar → write.
    owned_agent_tools=[
        "list_time_blocks",
        "list_events",
        "add_event",
        "create_time_block",
        "update_time_block",
        "delete_time_block",
        "set_available_exception",
        "clear_available_exception",
    ],
    read_only_agent_tools=["list_time_blocks", "list_events"],
    owned_block_types=["upcoming_events", "single_event"],
    owned_trash_types=["event", "time_block"],
    owned_search_providers=[
        SearchProviderSpec(key="events", label="Calendar", resolve=_search_calendar),
    ],
    migrations=[
        (
            "calendar:m020_backfill_calendar_installed_from_existing_data",
            m020_backfill_calendar_installed_from_existing_data,
        ),
    ],
    help_section={
        "id": "calendar",
        "icon": "📅",
        "title": "Calendar",
        "blurb": "One calendar for you and the family: events plus any tasks with a due date, as a day-by-day list under a week strip, or as a month grid, with a Mine / Family / All view.",
        "howto": [
            "The list shows the day you picked and the six after it: times on the left, each event's colour as a thin bar, tasks with a round circle you can tap to finish them. A thin orange line marks where you are in today.",
            "Tap a day in the week strip to jump to it; the arrows move a week (a month in the month grid) and Today brings you back.",
            "The calendar button next to New switches to the month grid and back; it remembers which you used last. Tap a day in the grid to see its list underneath.",
            'Click "New" and pick Event (a title, date, colour and notes) or Task.',
            "Tasks with due dates appear on their day automatically — no need to add them twice. Today also lists open tasks whose day has passed.",
            "Switch the view with the small Mine / Family / All switch: Mine (your own events and tasks, plus family tasks that are yours to do), Family (everything the family shares) or All. It remembers your choice.",
            "The ⋯ menu chooses which task priorities show (High, Medium, Low), and has Trash and this guide.",
            "A new event or task starts on the side you're looking at; pick Mine or Family in the editor to change it.",
            "Time blocks are the repeating parts of someone's week, like \"Available, Mon–Fri 7 AM–7 PM\" or \"Work, 6 AM–2 PM\": New → Time block, then the kind (Available, Work, Focus, House or Family), the hours and the days, and if you like a first and last date. An end time before the start runs into the next day. They show as tinted rows in the day list and as small dots on the month grid. Share one with the family so everyone sees those hours; a Parent can also add one to someone else's calendar with \"For\".",
            "Parents can choose, in the ⋯ menu, to show their filled private time to the other Parents as a grey \"Busy\" stretch: start and end only, never what it is. It is off until you switch it on, and only you can change yours.",
            "To change a block for one day only (a day off, or other hours), open it and use \"Changes for one day\". The usual hours stay for every other day.",
            "The ⋯ menu lists your time blocks (tap one to change or delete it) and can hide them from the day list.",
        ],
        "tips": [],
        "modules": ["calendar"],
    },
)
