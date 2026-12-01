"""Family module manifest: the Family view and what belongs to the whole family.

Tasks, events and goals are each Mine or Family (services/store/scoped.py,
services/family_scope.py). This module has no records of its own: it gives
the family side a page, a members list for "assign to", two dashboard blocks,
search over family records and the AI tools that work on family tasks.

It replaces the old Household module (2026-11-30), which kept a separate pool
of tasks and events with its own API (/api/v1/shared) and its own "can manage"
grant. Always on: every family has a family side.
"""

from module_registry import ModuleManifest, SearchProviderSpec, search_match
from services.store.scoped import FAMILY_STORE


def _get_router():
    from module_packages.family.backend.router import router

    return router


def _search_family_tasks(query: str, tags: list[str], user: dict) -> list[dict]:
    from services import task_service

    results = []
    for t in task_service.list_tasks(FAMILY_STORE):
        own_tags = t.get("tags") or []
        haystack = " ".join(filter(None, [t.get("title"), t.get("notes"), t.get("category")]))
        if search_match(query, tags, haystack, own_tags):
            results.append(
                {
                    "title": t["title"],
                    "snippet": t.get("notes"),
                    "tags": own_tags,
                    "record_id": t["id"],
                }
            )
    return results


def _search_family_goals(query: str, tags: list[str], user: dict) -> list[dict]:
    from module_packages.goals.backend import service as goals_service

    results = []
    for g in goals_service.list_goals(FAMILY_STORE):
        own_tags = g.get("tags") or []
        haystack = " ".join(filter(None, [g.get("title"), g.get("notes"), g.get("category")]))
        if search_match(query, tags, haystack, own_tags):
            results.append(
                {
                    "title": g["title"],
                    "snippet": g.get("notes"),
                    "tags": own_tags,
                    "record_id": g["id"],
                }
            )
    return results


def _search_family_events(query: str, tags: list[str], user: dict) -> list[dict]:
    from services import events_service

    results = []
    for e in events_service.list_events(FAMILY_STORE):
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


MODULE = ModuleManifest(
    id="family",
    display_name="Family",
    description="Everything shared with the whole family in one place: tasks, events and goals.",
    icon="🏠",
    version="2.0.0",
    router_prefix="/api/v1/family",
    router_tags=["family"],
    get_router=_get_router,
    owned_brain_paths=[],
    owned_agent_tools=[
        "library_search",
        "library_read",
        "complete_shared_task",
        "list_household_members",
        "list_shared_tasks",
        "add_shared_task",
        "update_shared_task",
        "delete_shared_task",
    ],
    read_only_agent_tools=[
        "library_search",
        "library_read",
        "list_household_members",
        "list_shared_tasks",
    ],
    owned_block_types=["family_tasks", "family_goals"],
    owned_search_providers=[
        SearchProviderSpec(key="tasks", label="Family Tasks", resolve=_search_family_tasks),
        SearchProviderSpec(key="goals", label="Family Goals", resolve=_search_family_goals),
        SearchProviderSpec(key="events", label="Family Events", resolve=_search_family_events),
    ],
    uninstallable=True,
    help_section={
        "id": "family",
        "icon": "🏡",
        "title": "Family",
        "blurb": "Every task, event and goal is either Mine (only you see it) or Family (everyone does). The Family page shows everything that is shared.",
        "howto": [
            "When you add or edit a task, event or goal, pick Mine or Family.",
            "Open Family to see everyone at a glance (how many family tasks each person has open, and a green dot when they're here now), the next thing on the family calendar (tap it to open the Calendar on the Family view), and the family's tasks: overdue first, then this week, then later.",
            "Switch the task list between Open and Done; tap a task to open it, tap its circle to tick it off.",
            "Anyone can tick off a family task that is assigned to them.",
            "The person who added a family item, and any Parent, can change or remove it. Only the person who added it can make it private again.",
            "Assign a family task to someone and it shows up in their own Tasks and Calendar with a 🏠 badge.",
        ],
        "tips": ["Guests can see family tasks and the family calendar, but can't add to them."],
        "modules": ["family"],
    },
)
