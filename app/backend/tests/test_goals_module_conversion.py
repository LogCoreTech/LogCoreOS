"""Migration correctness for Goals becoming a real module (2026-08-28) —
the fresh-vs-upgrade guard, the actual legacy type=="goal" Task -> Goal
record conversion (across a real user AND the household/team pools),
idempotency, and the metric-provider registry discovering Finance's/
Contacts' own registered providers once those modules are active. Mirrors
the rigor test_full_upgrade_migration_chain.py already established for the
other 13 modules' own upgrade migrations."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import testkit
from migrations import legacy
from migrations.runner import run_pending
from services import mod_store_service


def _seed_pre_existing_instance(brain):
    from services.file_service import write_json

    (brain / "_system").mkdir(parents=True, exist_ok=True)
    write_json(brain / "_system" / "features.json", {"profile": "personal", "roles": {}})


def test_fresh_install_installs_goals(brain):
    """Goals is one of the 4 modules (journal, calendar, notes, goals) that
    joined the fresh-install default baseline (2026-09-04 UX Polish Batch,
    item #12) — m031 no longer skips on a genuinely fresh instance. See
    docs/MEMORY.md's 2026-09-04 entry."""
    assert not (brain / "_system" / "features.json").exists()
    run_pending(brain)
    assert legacy.is_installed(brain, "goals")


def test_upgrade_marks_goals_installed(brain):
    _seed_pre_existing_instance(brain)
    run_pending(brain)
    assert legacy.is_installed(brain, "goals")


def _legacy_goal_task(task_id: str, title: str, **extra) -> dict:
    """A type=="goal" task as a file-era instance had it on disk."""
    return {
        "id": task_id,
        "title": title,
        "category": "Health",
        "priority": "Medium",
        "type": "goal",
        "status": "pending",
        "due_date": None,
        "notes": None,
        "created_at": "2026-01-01T00:00:00+00:00",
        **extra,
    }


def _goals_on_disk(store: str) -> list[dict]:
    from services.file_service import goals_path, read_json

    return read_json(goals_path(store), default={"goals": []}).get("goals", [])


def test_upgrade_converts_legacy_goal_tasks_to_real_goals(brain):
    from services.file_service import read_json, tasks_path, write_json

    testkit.legacy_user(brain, "Alice")
    _seed_pre_existing_instance(brain)
    write_json(
        tasks_path("Alice"),
        {"tasks": [_legacy_goal_task("g-1", "Old-style goal", due_date="2026-12-31")]},
    )

    run_pending(brain)

    # Removed from tasks.json
    assert not any(t["id"] == "g-1" for t in read_json(tasks_path("Alice"))["tasks"])

    # Present as a real Goal record with the same id
    goal = next((g for g in _goals_on_disk("Alice") if g["id"] == "g-1"), None)
    assert goal is not None
    assert goal["title"] == "Old-style goal"
    assert goal["due_date"] == "2026-12-31"


def test_upgrade_converts_pool_goal_tasks_too(brain):
    from services.file_service import tasks_path, write_json

    _seed_pre_existing_instance(brain)
    write_json(
        tasks_path("_household"),
        {
            "tasks": [
                {
                    "id": "pool-goal-1",
                    "title": "Family goal",
                    "category": "Home",
                    "type": "goal",
                    "status": "pending",
                    "due_date": None,
                    "notes": None,
                    "created_at": "2026-01-01T00:00:00+00:00",
                }
            ]
        },
    )

    run_pending(brain)

    goal = next((g for g in _goals_on_disk("_household") if g["id"] == "pool-goal-1"), None)
    assert goal is not None
    assert goal["title"] == "Family goal"


def test_migration_is_idempotent(brain):
    from services.file_service import tasks_path, write_json

    testkit.legacy_user(brain, "Alice")
    _seed_pre_existing_instance(brain)
    write_json(tasks_path("Alice"), {"tasks": [_legacy_goal_task("g-once", "Once")]})

    first = run_pending(brain)
    second = run_pending(brain)
    assert first > 0
    assert second == 0

    assert len([g for g in _goals_on_disk("Alice") if g["id"] == "g-once"]) == 1


def test_no_migration_name_collisions(brain):
    from module_registry import discover_manifests

    manifests, errors = discover_manifests()
    collisions = {mid: msg for mid, msg in errors.items() if "collision" in msg}
    assert not collisions
    assert "goals" in manifests


def test_metric_provider_registry_discovers_finance_and_contacts(brain):
    from module_registry import metric_providers

    mod_store_service.mark_installed("finance", by="test")
    mod_store_service.mark_installed("contacts", by="test")

    providers = metric_providers()
    assert "finance:budget_pct" in providers
    assert "contacts:number_field" in providers


def test_metric_provider_absent_when_owning_module_not_installed(brain):
    from module_registry import metric_providers

    providers = metric_providers()
    assert "finance:budget_pct" not in providers
    assert "contacts:number_field" not in providers
