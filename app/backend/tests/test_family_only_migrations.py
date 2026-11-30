"""m034-m036: the migrations that tidy an upgraded instance after the Business
workspace and Team pool were removed (2026-11-15, docs/FAMILY-CONVERSION-PLAN.md).

The one rule that matters most: they never touch anything under
USERS/{name}/Business/ or USERS/_team/ — those folders are the only copy of
that data, so every test below hashes them before and after.
"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from migrations import legacy as legacy_files
from migrations.runner import (
    m034_family_only_settings,
    m035_family_only_cleanup,
    m036_family_only_notice,
    run_pending,
)
from services import mod_store_service, suggestions_service
from services.file_service import read_json, write_json


def _tree_hash(folder: Path) -> str:
    digest = hashlib.sha256()
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(str(f.relative_to(folder)).encode())
        digest.update(f.read_bytes())
    return digest.hexdigest()


def _user(uid, name, role="member", **extra):
    return {
        "id": uid,
        "email": f"{name.lower()}@example.com",
        "name": name,
        "role": role,
        "created_at": "2026-01-01T00:00:00+00:00",
        **extra,
    }


@pytest.fixture()
def legacy(brain):
    """An instance as it looked just before the conversion: Alice (admin) and
    Bob had both workspaces, a Team pool, business dashboards/keys/bank maps."""
    system = brain / "_system"
    write_json(
        system / "auth.json",
        {
            "settings": {
                "session_minutes": 90,
                "enabled_workspaces": ["personal", "business"],
                "allow_open_registration": True,
            },
            "users": [
                _user(
                    "u1",
                    "Alice",
                    "admin",
                    workspaces=["personal", "business"],
                    disabled_modules={"personal": ["journal", "team"], "business": ["finance"]},
                    shortcuts={"personal": ["tasks", "notes"], "business": ["leads"]},
                    default_dashboard_id={"personal": "dash-personal", "business": "dash-biz"},
                    pool_edit=["household", "team"],
                ),
                _user(
                    "u2",
                    "Bob",
                    workspaces=["personal"],
                    disabled_modules=["journal", "automations_business"],
                    shortcuts=["tasks"],
                    default_dashboard_id="dash-bob",
                    pool_edit=["household"],
                ),
            ],
        },
    )
    write_json(
        system / "features.json",
        {
            "profile": "business",
            "roles": {
                "member": {"tasks": True, "team": True, "automations_business": False},
                "guest": {"tasks": True, "team": False},
            },
        },
    )
    mod_store_service.mark_installed("team", by="test")

    users = brain / "USERS"
    # The data that must never be touched:
    write_json(
        users / "Alice" / "Business" / "Tasks" / "tasks.json",
        {"tasks": [{"id": "t1", "title": "Quote the Smith job"}]},
    )
    write_json(users / "Alice" / "Business" / "Dashboards" / "dashboards.json", _dashboards())
    (users / "_team" / "Notes").mkdir(parents=True)
    (users / "_team" / "Notes" / "playbook.md").write_text("# Team playbook\n")
    write_json(users / "_team" / "Dashboards" / "dashboards.json", _dashboards())
    # Bob's Business folder is just the old empty placeholder:
    (users / "Bob" / "Business").mkdir(parents=True)
    (users / "Bob" / "Business" / ".gitkeep").write_text("")
    write_json(users / "Bob" / "Business" / "Tasks" / "tasks.json", {"tasks": []})

    # Dashboards that still hold removed block types:
    write_json(users / "Alice" / "Dashboards" / "dashboards.json", _dashboards())
    write_json(users / "_household" / "Dashboards" / "dashboards.json", _dashboards())
    write_json(
        system / "dashboard_templates.json",
        {"templates": [{"id": "tpl", "blocks": _dashboards()["dashboards"][0]["blocks"]}]},
    )

    write_json(
        system / "api_keys.json",
        {
            "keys": [
                {"id": "k-int", "kind": "integration", "secret_hash": "x", "user_id": "u1"},
                {
                    "id": "k-both",
                    "kind": "mcp",
                    "secret_hash": "x",
                    "user_id": "u2",
                    "grants": {
                        "personal": {"access": {"tasks": "read"}, "tool_overrides": {}},
                        "business": {"access": {"finance": "write"}, "tool_overrides": {}},
                    },
                    "proposed_grants": {
                        "personal": {"access": {"tasks": "write"}, "tool_overrides": {}},
                    },
                },
                {
                    "id": "k-biz",
                    "kind": "mcp",
                    "secret_hash": "x",
                    "user_id": "u1",
                    "grants": {"business": {"access": {"tasks": "read"}, "tool_overrides": {}}},
                },
                {
                    "id": "k-flat",
                    "kind": "mcp",
                    "secret_hash": "x",
                    "user_id": "u1",
                    "grants": {"access": {"notes": "read"}, "tool_overrides": {}},
                },
            ],
            "requests": [],
        },
    )
    write_json(
        users / "Alice" / "Finance" / "simplefin.json",
        {
            "account_map": [
                {
                    "simplefin_account_id": "A1",
                    "enabled": True,
                    "target": {
                        "store": "self",
                        "workspace": "personal",
                        "book_id": "b",
                        "account_id": "a",
                    },
                },
                {
                    "simplefin_account_id": "A2",
                    "enabled": True,
                    "target": {
                        "store": "team",
                        "workspace": "business",
                        "book_id": "b",
                        "account_id": "a",
                    },
                },
            ]
        },
    )
    write_json(
        users / "Alice" / "agent" / "pending_turns.json",
        {
            "pending": [
                {"run_id": "r1", "workspace": "personal"},
                {"run_id": "r2", "workspace": "business"},
            ]
        },
    )
    return brain


def _dashboards():
    return {
        "dashboards": [
            {
                "id": "d1",
                "name": "Home",
                "blocks": [
                    {"id": "b1", "type": "top3_tasks", "config": {}},
                    {"id": "b2", "type": "team_tasks", "config": {}},
                    {"id": "b3", "type": "linked_deals", "config": {}},
                    {"id": "b4", "type": "team_goals", "config": {}},
                ],
            }
        ]
    }


def _protected(brain):
    users = brain / "USERS"
    return {
        "alice_business": _tree_hash(users / "Alice" / "Business"),
        "bob_business": _tree_hash(users / "Bob" / "Business"),
        "team": _tree_hash(users / "_team"),
    }


def test_m034_flattens_settings_and_users(legacy):
    m034_family_only_settings(legacy)

    auth = read_json(legacy / "_system" / "auth.json")
    assert auth["settings"] == {"session_minutes": 90}
    alice, bob = auth["users"]
    assert "workspaces" not in alice and "workspaces" not in bob
    assert alice["disabled_modules"] == ["journal"]  # personal list, minus the removed Team id
    assert alice["shortcuts"] == ["tasks", "notes"]
    assert alice["default_dashboard_id"] == "dash-personal"
    assert alice["pool_edit"] == ["household"]
    assert bob["disabled_modules"] == ["journal"]  # removed id pruned from a flat list too
    assert bob["shortcuts"] == ["tasks"] and bob["default_dashboard_id"] == "dash-bob"

    features = read_json(legacy / "_system" / "features.json")
    assert "profile" not in features
    assert features["roles"]["member"] == {"tasks": True}
    assert features["roles"]["guest"] == {"tasks": True}
    assert not legacy_files.is_installed(legacy, "team")


def test_m035_cleans_dashboards_keys_bank_maps_and_turns(legacy):
    m035_family_only_cleanup(legacy)

    for path in (
        legacy / "USERS" / "Alice" / "Dashboards" / "dashboards.json",
        legacy / "USERS" / "_household" / "Dashboards" / "dashboards.json",
    ):
        blocks = read_json(path)["dashboards"][0]["blocks"]
        assert [b["type"] for b in blocks] == ["top3_tasks"]
    template = read_json(legacy / "_system" / "dashboard_templates.json")["templates"][0]
    assert [b["type"] for b in template["blocks"]] == ["top3_tasks"]

    keys = {k["id"]: k for k in read_json(legacy / "_system" / "api_keys.json")["keys"]}
    assert keys["k-int"].get("revoked_at")  # lead-intake key
    assert keys["k-biz"].get("revoked_at")  # Business-only grants: nothing left to use
    assert not keys["k-both"].get("revoked_at")
    assert keys["k-both"]["grants"] == {"access": {"tasks": "read"}, "tool_overrides": {}}
    assert keys["k-both"]["proposed_grants"] == {"access": {"tasks": "write"}, "tool_overrides": {}}
    assert not keys["k-flat"].get("revoked_at")
    assert keys["k-flat"]["grants"] == {"access": {"notes": "read"}, "tool_overrides": {}}

    mappings = read_json(legacy / "USERS" / "Alice" / "Finance" / "simplefin.json")["account_map"]
    assert [m["enabled"] for m in mappings] == [True, False]

    pending = read_json(legacy / "USERS" / "Alice" / "agent" / "pending_turns.json")["pending"]
    assert [p["run_id"] for p in pending] == ["r1"]


def test_m036_notifies_only_people_with_real_business_data(legacy):
    m036_family_only_notice(legacy)

    alice = read_json(suggestions_service._notifications_path("Alice"))["notifications"]
    titles = [n["title"] for n in alice]
    assert "Your old Business data is no longer shown" in titles
    assert "The old shared Team data is no longer shown" in titles  # Alice is an admin
    assert all("action" not in n for n in alice)  # plain notices: no accept/decline buttons
    bob = suggestions_service._notifications_path("Bob")
    assert not bob.exists() or not read_json(bob)["notifications"]  # only an empty placeholder


def test_none_of_them_touch_business_or_team_data(legacy):
    before = _protected(legacy)

    m034_family_only_settings(legacy)
    m035_family_only_cleanup(legacy)
    m036_family_only_notice(legacy)

    assert _protected(legacy) == before


def test_running_them_again_changes_nothing(legacy):
    m034_family_only_settings(legacy)
    m035_family_only_cleanup(legacy)
    snapshot = {
        name: (legacy / "_system" / name).read_text()
        for name in ("auth.json", "features.json", "api_keys.json")
    }
    dashboards = (legacy / "USERS" / "Alice" / "Dashboards" / "dashboards.json").read_text()

    m034_family_only_settings(legacy)
    m035_family_only_cleanup(legacy)

    for name, text in snapshot.items():
        assert (legacy / "_system" / name).read_text() == text
    assert (legacy / "USERS" / "Alice" / "Dashboards" / "dashboards.json").read_text() == dashboards


def test_the_full_chain_applies_them_once_on_an_upgraded_instance(legacy):
    before = _protected(legacy)

    run_pending(legacy)
    assert (
        "m034_family_only_settings" in read_json(legacy / "_system" / "migrations.json")["applied"]
    )
    assert _protected(legacy) == before
    assert run_pending(legacy) == 0  # nothing pending on the second boot


def test_fresh_install_is_a_no_op(brain):
    # A brand-new instance has no auth.json, no keys, no users — must not raise.
    m034_family_only_settings(brain)
    m035_family_only_cleanup(brain)
    m036_family_only_notice(brain)
    assert not (brain / "USERS").exists()
