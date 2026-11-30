"""Family rework cleanup migrations (docs/FAMILY-REWORK-PLAN.md): each removed
module's saved references are tidied, and nobody's own data folder is touched."""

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
    assert not mod_store_service.is_installed("automations")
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
