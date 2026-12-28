"""Family rework cleanup migrations (docs/FAMILY-REWORK-PLAN.md): each removed
module's saved references are tidied, and nobody's own data folder is touched."""

from migrations import legacy
from migrations.runner import m037_remove_automations
from services import mod_store_service
from services.file_service import read_json, write_json


def _seed(brain):
    system = brain / "_system"
    write_json(
        system / "auth.json",
        {
            "users": [
                {
                    "id": "u1",
                    "name": "Pat",
                    "disabled_modules": ["automations", "finance"],
                    "shortcuts": ["tasks", "automations"],
                },
                {"id": "u2", "name": "Sam"},
            ]
        },
    )
    write_json(
        system / "features.json",
        {
            "roles": {
                "member": {"tasks": True, "automations": True},
                "guest": {"automations": False},
            }
        },
    )
    blocks = [
        {"id": "a", "type": "task_list", "config": {}},
        {"id": "b", "type": "workflow_status", "config": {"workflow_id": "w1"}},
        {"id": "c", "type": "inbox_summary", "config": {}},
        {"id": "d", "type": "nav_button", "config": {"module": "automations"}},
        {"id": "e", "type": "nav_button", "config": {"module": "tasks"}},
    ]
    for store in ("Pat", "_household"):
        write_json(
            brain / "USERS" / store / "Dashboards" / "dashboards.json",
            {"dashboards": [{"id": "d1", "name": "Home", "blocks": list(blocks)}]},
        )
    write_json(
        brain / "USERS" / "Pat" / "Dashboards" / "templates.json",
        {"templates": [{"id": "t1", "blocks": list(blocks)}]},
    )
    write_json(
        system / "dashboard_templates.json", {"templates": [{"id": "g1", "blocks": list(blocks)}]}
    )
    write_json(
        system / "api_keys.json",
        {
            "keys": [
                {
                    "id": "k1",
                    "kind": "mcp",
                    "grants": {
                        "access": {"tasks": "write", "automations": "read"},
                        "tool_overrides": {"list_tasks": True},
                    },
                }
            ],
            "requests": [{"id": "r1", "grants": {"access": {"automations": "write"}}}],
        },
    )
    write_json(system / "automations_config.json", {"api_token": "secret"})
    write_json(system / "n8n_config.json", {"api_key": "secret"})
    write_json(brain / "USERS" / "Pat" / "Automations" / "workflows.json", [{"id": "w1"}])
    mod_store_service.mark_installed("automations", by="test")


def test_m037_tidies_references_and_keeps_user_data(brain):
    _seed(brain)

    m037_remove_automations(brain)

    system = brain / "_system"
    pat = read_json(system / "auth.json")["users"][0]
    assert pat["disabled_modules"] == ["finance"]
    assert pat["shortcuts"] == ["tasks"]
    roles = read_json(system / "features.json")["roles"]
    assert roles == {"member": {"tasks": True}, "guest": {}}

    def kept(path, key):
        return [b["id"] for b in read_json(path)[key][0]["blocks"]]

    for store in ("Pat", "_household"):
        assert kept(brain / "USERS" / store / "Dashboards" / "dashboards.json", "dashboards") == [
            "a",
            "e",
        ]
    assert kept(brain / "USERS" / "Pat" / "Dashboards" / "templates.json", "templates") == [
        "a",
        "e",
    ]
    assert kept(system / "dashboard_templates.json", "templates") == ["a", "e"]

    keys = read_json(system / "api_keys.json")
    assert keys["keys"][0]["grants"] == {
        "access": {"tasks": "write"},
        "tool_overrides": {"list_tasks": True},
    }
    assert keys["requests"][0]["grants"] == {"access": {}}

    assert not (system / "automations_config.json").exists()
    assert not (system / "n8n_config.json").exists()
    assert not legacy.is_installed(brain, "automations")
    # A person's own old workflow records stay on disk.
    assert read_json(brain / "USERS" / "Pat" / "Automations" / "workflows.json") == [{"id": "w1"}]


def test_m037_is_a_no_op_on_a_fresh_instance(brain):
    m037_remove_automations(brain)  # nothing to tidy, nothing raised
    m037_remove_automations(brain)


def test_old_automations_folder_is_hidden_from_brain_browser_and_ai():
    from routers.brain import _ALWAYS_SKIP
    from services.agent_service import _brain_skip

    assert "Automations" in _ALWAYS_SKIP
    assert "Automations" in _brain_skip({"disabled_modules": []})


def test_m038_tidies_asset_references_and_keeps_asset_data(brain):
    from migrations.runner import m038_remove_assets

    system = brain / "_system"
    write_json(
        system / "auth.json",
        {
            "users": [
                {"id": "u1", "name": "Pat", "disabled_modules": ["assets"], "shortcuts": ["assets"]}
            ]
        },
    )
    write_json(system / "features.json", {"roles": {"member": {"assets": True, "tasks": True}}})
    blocks = [
        {"id": "a", "type": "task_list", "config": {}},
        {"id": "b", "type": "collection", "config": {"template_id": "t"}},
        {"id": "c", "type": "linked_assets", "config": {"contact_id": "c1"}},
        {"id": "d", "type": "status_button", "config": {"record_type": "asset", "asset_id": "x"}},
        {"id": "e", "type": "status_button", "config": {"record_type": "task", "task_id": "t1"}},
        {"id": "f", "type": "custom_fields", "config": {"asset_id": "x"}},
        {"id": "g", "type": "custom_fields", "config": {"contact_id": "c1"}},
        {"id": "h", "type": "finance_activity", "config": {"asset_id": "x", "book_id": "b1"}},
        {"id": "i", "type": "nav_button", "config": {"module": "assets", "record_id": "x"}},
    ]
    dash = brain / "USERS" / "Pat" / "Dashboards" / "dashboards.json"
    write_json(
        dash,
        {
            "dashboards": [
                {"id": "d1", "blocks": list(blocks), "subject_type": "asset", "subject_id": "x"},
                {"id": "d2", "blocks": [], "subject_type": "contact", "subject_id": "c1"},
            ]
        },
    )
    write_json(
        system / "dashboard_templates.json",
        {"templates": [{"id": "g1", "subject_type": "asset", "blocks": list(blocks)}]},
    )
    write_json(
        system / "api_keys.json",
        {
            "keys": [
                {
                    "id": "k1",
                    "grants": {
                        "access": {"assets": "write", "tasks": "read"},
                        "tool_overrides": {"delete_asset": False, "list_tasks": True},
                    },
                }
            ]
        },
    )
    write_json(
        brain / "USERS" / "Pat" / "notifications.json",
        {
            "notifications": [
                {"id": "n1", "source": "assets", "status": "pending", "action": {"type": "share"}},
                {
                    "id": "n2",
                    "source": "finance",
                    "status": "pending",
                    "action": {"type": "finance_share"},
                },
            ]
        },
    )
    write_json(system / "assets_share_index.json", {"x": 1})
    write_json(system / "asset_templates.json", {"templates": [{"id": "t"}]})
    write_json(brain / "USERS" / "Pat" / "Assets" / "assets.json", {"assets": [{"id": "x"}]})
    legacy.mark_installed(brain, "assets", by="test")

    m038_remove_assets(brain)

    pat = read_json(system / "auth.json")["users"][0]
    assert pat["disabled_modules"] == [] and pat["shortcuts"] == []
    assert read_json(system / "features.json")["roles"]["member"] == {"tasks": True}

    d1, d2 = read_json(dash)["dashboards"]
    assert [b["id"] for b in d1["blocks"]] == ["a", "e", "g", "h"]
    assert d1["blocks"][3]["config"] == {"book_id": "b1"}
    assert d1["subject_type"] is None and d1["subject_id"] is None
    assert d2["subject_type"] == "contact" and d2["subject_id"] == "c1"
    template = read_json(system / "dashboard_templates.json")["templates"][0]
    assert [b["id"] for b in template["blocks"]] == ["a", "e", "g", "h"]
    assert template["subject_type"] is None

    assert read_json(system / "api_keys.json")["keys"][0]["grants"] == {
        "access": {"tasks": "read"},
        "tool_overrides": {"list_tasks": True},
    }
    n1, n2 = read_json(brain / "USERS" / "Pat" / "notifications.json")["notifications"]
    assert n1["status"] == "resolved" and "action" not in n1
    assert n2["status"] == "pending" and n2["action"] == {"type": "finance_share"}

    assert not (system / "assets_share_index.json").exists()
    assert not legacy.is_installed(brain, "assets")
    # A person's assets and the instance's templates stay on disk.
    assert read_json(brain / "USERS" / "Pat" / "Assets" / "assets.json") == {
        "assets": [{"id": "x"}]
    }
    assert read_json(system / "asset_templates.json") == {"templates": [{"id": "t"}]}

    m038_remove_assets(brain)  # running again changes nothing
    assert [b["id"] for b in read_json(dash)["dashboards"][0]["blocks"]] == ["a", "e", "g", "h"]


def test_m039_keeps_everyones_access_the_same(brain):
    """Old role maps -> fixed roles + per-account switches, with the same
    effective access before and after for every account."""
    from migrations.runner import m039_fixed_family_roles
    from services import features_service

    for module_id in ("finance", "contacts", "notes", "journal", "calendar", "household", "goals"):
        legacy.mark_installed(brain, module_id, by="test")  # what the migration reads
        mod_store_service.mark_installed(module_id, by="test")  # what the app reads
    all_ids = set(features_service.all_module_ids())

    system = brain / "_system"
    old_roles = {
        "member": {m: True for m in all_ids} | {"journal": False},  # an admin switched one off
        "guest": {m: True for m in all_ids} | {"finance": False, "contacts": False},
        "cleaner": {
            m: m in ("dashboard", "tasks", "calendar", "household", "notes") for m in all_ids
        },
        "teen": {m: m not in ("finance", "contacts") for m in all_ids},
    }
    write_json(system / "features.json", {"roles": old_roles})
    users = [
        {"id": "1", "name": "Mom", "feature_role": "member"},
        {"id": "2", "name": "Dad"},  # no stored role: was treated as member
        {"id": "3", "name": "Gran", "feature_role": "guest", "disabled_modules": ["goals"]},
        {"id": "4", "name": "Cleaner", "feature_role": "cleaner"},
        {"id": "5", "name": "Teen", "feature_role": "teen"},
    ]
    write_json(system / "auth.json", {"users": users})

    def old_effective(user):
        role_map = old_roles.get(user.get("feature_role") or "member") or old_roles["member"]
        return {m for m, on in role_map.items() if not on} | set(user.get("disabled_modules") or [])

    before = {u["name"]: old_effective(u) & all_ids for u in users}

    m039_fixed_family_roles(brain)

    after_users = {u["name"]: u for u in read_json(system / "auth.json")["users"]}
    for name, user in after_users.items():
        effective = set(
            features_service.get_effective_disabled(
                user["feature_role"],
                user["disabled_modules"],
                user_name=name,
                enabled_modules=user["enabled_modules"],
            )
        )
        assert effective & all_ids == before[name], name

    assert after_users["Mom"]["feature_role"] == "member"
    assert after_users["Dad"]["feature_role"] == "member"
    assert after_users["Gran"]["feature_role"] == "guest"
    assert after_users["Cleaner"]["feature_role"] == "guest"  # closest fixed role
    assert after_users["Teen"]["feature_role"] == "kid"

    features = read_json(system / "features.json")
    assert "roles" not in features and features["roles_version"] == 2

    snapshot = read_json(system / "auth.json")
    m039_fixed_family_roles(brain)  # second run changes nothing
    assert read_json(system / "auth.json") == snapshot


def test_role_defaults_and_per_account_switches(brain):
    from services import features_service

    for module_id in ("finance", "contacts", "notes", "calendar", "household"):
        mod_store_service.mark_installed(module_id, by="test")

    parent = set(features_service.get_effective_disabled("member", [], user_name="A"))
    kid = set(features_service.get_effective_disabled("kid", [], user_name="A"))
    guest = set(features_service.get_effective_disabled("guest", [], user_name="A"))
    assert not ({"finance", "contacts", "notes", "tasks"} & parent)
    assert "contacts" in kid and not ({"finance", "notes", "tasks", "calendar"} & kid)
    assert {"finance", "contacts", "notes", "chat"} <= guest
    # deny by default (helper accounts, 2026-12-27): a Guest has nothing on until a parent toggles sections
    assert {"tasks", "calendar", "dashboard"} <= guest

    # Switch one on for a kid, one off for a parent.
    kid_plus = features_service.get_effective_disabled(
        "kid", [], user_name="A", enabled_modules=["finance"]
    )
    assert "finance" not in kid_plus and "contacts" in kid_plus
    assert "notes" in features_service.get_effective_disabled("member", ["notes"], user_name="A")

    # Unknown / old custom role ids and "parent" all mean Parent.
    assert features_service.normalize_role("cleaner") == "member"
    assert features_service.normalize_role("Parent") == "member"
    assert features_service.normalize_role(None) == "member"
    assert features_service.load_features()["labels"] == {
        "member": "Parent",
        "kid": "Kid",
        "guest": "Guest",
    }
