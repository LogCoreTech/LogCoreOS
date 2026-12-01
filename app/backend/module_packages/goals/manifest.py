"""Goals module manifest. See module_registry.py for the ModuleManifest
contract and docs/MEMORY.md's 2026-08-28 entry for the full design.

Not a mechanical conversion like the prior 13 modules (there was no
routers/goals.py or services/goals_service.py to move) — Goals used to be
100% Task records with type=="goal", filtered client-side, riding on Tasks'
own permission gate (App.jsx's /goals route used moduleId="tasks"; no
require_module("goals") existed anywhere). This is a genuinely new module,
scoped through direct interview after the 13-module rollout finished, built
on real requirements: subgoals nested inside goals (unbounded depth, mirrors
Assets' own parent_id/collect_subtree_ids pattern), linked Tasks (a new
goal_id field on Task, mirrors the existing asset_id field), a metric picker
that can pull a goal's completion percentage from live data in another
module, and a "ME" view of root-level goals as life goals.

services/module_packages/goals/backend/service.py deliberately stays fully
inside this package (unlike task_service.py/assets_service.py/etc., which
stay core because of real external consumers) — nothing outside this
package needs Goals data directly. Goals doesn't get the per-user
share-handshake pattern Assets/Finance/Contacts/Notes use (no shared_with/
contributors on an individual goal — only pool visibility), so
services/user_deletion_service.py needs no Goals-specific handling: a
user's personal goals are deleted with the rest of their Brain folder, same
as their Tasks already are.

Pool (household) goals are served from THIS module's own router, not
from household's — the same "a single owning module serves personal
+ pool" shape Finance/Contacts/Assets/Notes already use, not the older
per-pool-router shape Tasks/Calendar predate. This ties pool-goal
availability to Goals' OWN install state. household_goals
dashboard BLOCK is the one exception — it lives in household's
own dashboard_block.py, gated module="household" (not
"goals"), mirroring household_tasks' own established precedent
exactly (gate on pool membership, not on the underlying data-owning
module).

The metric-provider mechanism (ModuleManifest.owned_metric_providers,
module_registry.metric_providers()) is generic, extensible infrastructure
added alongside this conversion — Goals itself contains ZERO
module-specific metric logic; it just discovers and lists whatever's
registered. v1 ships three providers: the built-in tree/task rollup (native
to Goals, not through the registry at all), "manual" (a logged-history
number the user enters by hand, also native), and two real
registry-discovered ones declared on THEIR OWN owning modules' manifests —
Finance's budget-category percent (module_packages/finance/manifest.py) and
Contacts' number-type custom field (module_packages/contacts/manifest.py).
Assets/Journal/Calendar/Home Assistant/Automations providers are deliberate
fast-follow, not built in this pass — the mechanism supports them being
added later exactly like this without touching Goals' own code at all.

type=="goal" is no longer a valid Task type at all —
routers/_task_models.py's Literal dropped it, task_service.py's
cleanup_done_goals() (the old "Clear completed" mechanism) was removed
outright since Goals now owns that concept over real Goal records instead,
and priority_service.py's/recurring_service.py's own now-dead
goal-exclusion filters were simplified away."""

from pathlib import Path

from module_registry import ModuleManifest, SearchProviderSpec, search_match


def _get_router():
    from module_packages.goals.backend.router import router

    return router


def _search_goals(query: str, tags: list[str], user: dict) -> list[dict]:
    from module_packages.goals.backend import service as goals_service

    results = []
    for g in goals_service.list_goals(user["name"]):
        haystack = " ".join(filter(None, [g.get("title"), g.get("notes"), g.get("category")]))
        if not search_match(query, tags, haystack, g.get("tags") or []):
            continue
        results.append(
            {
                "title": g["title"],
                "snippet": g.get("notes"),
                "tags": g.get("tags") or [],
                "record_id": g["id"],
            }
        )
    return results


def m031_migrate_goals(brain: Path) -> None:
    """Does two things in one pass: marks goals installed, and converts every
    existing type=="goal" Task (across every real user and
    the household pool) into a real Goal record, removing it from
    tasks.json — a no-op on a genuinely fresh instance with no legacy
    goal-tasks to convert. Journal, Calendar, Notes, and Goals joined the
    fresh-install default baseline (2026-09-04 UX Polish Batch, item #12) —
    unlike the other optional modules, this migration no longer skips on a
    genuinely fresh instance (no `_system/features.json` yet); it runs
    unconditionally, once, on any instance, fresh or upgrading. See
    docs/MEMORY.md's 2026-09-04 entry for the full rationale."""
    from services.file_service import brain_path

    if brain != brain_path():
        return  # test/alternate brain root — file_service helpers always read the live one

    from migrations import legacy

    legacy.mark_installed(brain, "goals", by="migration:m031")

    from module_packages.goals.backend.service import goal_from_legacy_task
    from services.file_service import goals_path, read_json, tasks_path, write_json

    stores: list[str] = [u["name"] for u in legacy.list_users(brain)]
    stores.append("_household")

    for store_user in stores:
        tpath = tasks_path(store_user)
        tdata = read_json(tpath, default={"tasks": []})
        goal_tasks = [t for t in tdata.get("tasks", []) if t.get("type") == "goal"]
        if not goal_tasks:
            continue

        gdata = read_json(goals_path(store_user), default={"goals": []})
        gdata["goals"] = list(gdata.get("goals", [])) + [
            goal_from_legacy_task(t) for t in goal_tasks
        ]
        write_json(goals_path(store_user), gdata)

        moved_ids = {t["id"] for t in goal_tasks}
        tdata["tasks"] = [t for t in tdata["tasks"] if t["id"] not in moved_ids]
        write_json(tpath, tdata)


def _on_new_user(brain: Path, user_name: str) -> None:
    """2026-09-04 UX Polish Batch item #11 — one seeded example goal per new
    user, prefixed "Example: " so it's obviously safe to delete."""
    from services.seed_data_service import seed_goal

    seed_goal(user_name)


MODULE = ModuleManifest(
    id="goals",
    display_name="Goals",
    description="Bigger outcomes broken into subgoals and linked tasks, with an optional live metric to track real progress.",
    icon="🎯",
    version="1.0.0",
    router_prefix="/api/v1/goals",
    router_tags=["goals"],
    get_router=_get_router,
    on_new_user=_on_new_user,
    owned_brain_paths=["Goals"],
    owned_agent_tools=[
        "list_goals",
        "get_goal",
        "create_goal",
        "update_goal",
        "delete_goal",
        "link_task_to_goal",
        "unlink_task_from_goal",
    ],
    read_only_agent_tools=["list_goals", "get_goal"],
    owned_block_types=["goals_progress"],
    owned_trash_types=["goal"],
    owned_search_providers=[
        SearchProviderSpec(key="goals", label="Goals", resolve=_search_goals),
    ],
    migrations=[
        ("goals:m031_migrate_goals", m031_migrate_goals),
    ],
    help_section={
        "id": "goals",
        "icon": "🎯",
        "title": "Goals",
        "blurb": "Bigger outcomes than a daily task — broken into subgoals and linked tasks, with an optional live metric so progress updates itself instead of needing a manual checkmark.",
        "howto": [
            "Create a goal, then add subgoals underneath it — a subgoal can have its own subgoals, as deep as you need.",
            "Link an existing task to a goal, or create a new one straight from the goal's own page — linked tasks show up right alongside its subgoals.",
            "You can also link an already-existing goal in as a subgoal instead of creating a new one — it moves there from wherever it was before.",
            "The small Mine / 🏠 Family switch picks your own goals or the family's shared goals.",
            "The card on top counts how many goals are on pace and names the one that needs a push. Each goal row has a thin progress bar and one line: how far along it is, its date, whether it's on pace, and how many of its steps are done. Sub-goals and linked tasks sit indented under it; the arrow folds them away.",
            "The menu next to the switch picks In progress, Done or All, a due window (today, this week, month, quarter, year or any time), a tag, and has Trash and this guide.",
            "Set a metric on a goal — pull live data from Finance (a budget category's percent), a number field on one of your Contacts, your own weight, or just log a number by hand (pages read, anything you track over time).",
            "Metrics can count up to a target (savings, pages read) or down to one (weight, debt) — pick the direction when you set the target.",
            "A goal with no metric and no subgoals/tasks underneath it is a plain manual checkbox, same as before.",
            "A goal with subgoals or linked tasks (and no metric of its own) shows their combined progress automatically — a linked recurring task contributes its own real completion rate, not just whether it happens to be checked off today.",
            "Deleting a goal with subgoals asks whether to delete them too or just move them up a level, and separately whether to delete its linked tasks or just unlink them.",
            "Ask the AI to break a goal into tasks — the tasks it creates link back to the goal automatically.",
            "Add tags to a goal or task to group them beyond category — click a tag anywhere to filter the list down to just that tag.",
        ],
        "tips": [
            "A goal with both a target value and a due date shows whether you're on pace to hit it.",
            "You'll get a notification the moment a goal's progress crosses 100%.",
            'Tags are shared between Goals and Tasks — tag something "urgent" in either place and it means the same thing in both.',
            "The pool tab only shows up if your household is set up — everyone in it sees the same shared goals by default.",
            "Each linked recurring task has its own \"Counts toward this goal's progress\" checkbox — turn it off to track its completion rate for your own reference without it moving the goal's overall percentage; a newly linked recurring task starts with it off until you turn it on.",
            "A goal you log by hand (weight, savings, anything numeric) shows a trend graph of every value you've logged, with a Calendar view alongside it if you'd rather see which days you logged on.",
            'Click "Show history" under any linked recurring task to see its own completed/missed calendar without leaving the goal.',
        ],
        "modules": ["goals"],
    },
)
