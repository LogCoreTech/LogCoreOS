"""The generic stores: per-person kv and Collection (a list of records per
owner), plus the importer that copies file-era records into the database."""

import threading

import pytest

import testkit
from migrations import importer, legacy
from services import auth_service, db, mod_store_service
from services.file_service import write_json
from services.store import kv, user_kv
from services.store.collection import Collection, delete_owner_everywhere

ALL_FAMILIES = [name for name, _fn in importer.FAMILIES]


@pytest.fixture()
def things():
    """A real collection on a table made for this test only. It is taken out
    of the collection registry again afterwards, so account deletion in other
    tests doesn't sweep a table that no longer exists."""
    from services.store import collection as collection_module

    db.execute("""
        CREATE TABLE IF NOT EXISTS t_things (
            owner text NOT NULL, id text NOT NULL, ord integer NOT NULL, data jsonb NOT NULL,
            PRIMARY KEY (owner, id)
        )
        """)
    coll = Collection("t_things")
    yield coll
    collection_module._registry.remove(coll)
    db.execute("DROP TABLE IF EXISTS t_things")


# --- user_kv ----------------------------------------------------------------


def test_user_kv_is_separate_per_owner():
    user_kv.set("Ann", "prefs", {"theme": "dark"})
    user_kv.set("Bo", "prefs", {"theme": "light"})
    assert user_kv.get("Ann", "prefs") == {"theme": "dark"}
    assert user_kv.get("Cy", "prefs", {"theme": "auto"}) == {"theme": "auto"}
    assert user_kv.has("Bo", "prefs") and not user_kv.has("Bo", "other")
    assert user_kv.owners("prefs") == ["Ann", "Bo"]
    assert user_kv.update("Ann", "prefs", lambda p: {**p, "size": 2}) == {
        "theme": "dark",
        "size": 2,
    }
    assert user_kv.update("Ann", "count", lambda n: n + 1, default=0) == 1
    assert user_kv.delete("Bo", "prefs") is True
    assert user_kv.delete_owner("Ann") == 2
    assert user_kv.owners("prefs") == []


def test_kv_default_is_copied_not_shared():
    default = {"items": []}
    kv.get("nope", default)["items"].append(1)
    assert default == {"items": []}


# --- Collection -------------------------------------------------------------


def test_collection_keeps_list_order_and_whole_records(things):
    things.replace("Ann", [{"id": "b", "n": 2, "tags": ["x"]}, {"id": "a", "n": 1}])
    assert things.items("Ann") == [{"id": "b", "n": 2, "tags": ["x"]}, {"id": "a", "n": 1}]
    assert things.get("Ann", "a") == {"id": "a", "n": 1}
    assert things.get("Ann", "zzz") is None
    assert things.items("Bo") == []
    assert things.count("Ann") == 2
    assert things.owners() == ["Ann"]


def test_collection_update_mutates_in_place_or_returns_a_new_list(things):
    things.append("Ann", {"id": "1", "title": "one"})

    def in_place(items):
        items[0]["title"] = "ONE"
        items.insert(0, {"id": "0", "title": "zero"})

    assert [i["id"] for i in things.update("Ann", in_place)] == ["0", "1"]
    assert things.update("Ann", lambda items: [i for i in items if i["id"] != "0"]) == [
        {"id": "1", "title": "ONE"}
    ]
    assert things.items("Ann") == [{"id": "1", "title": "ONE"}]


def test_collection_writes_only_what_changed(things):
    things.replace("Ann", [{"id": str(i), "n": i} for i in range(5)])
    before = {r["id"]: r["xmin"] for r in db.fetch_all("SELECT id, xmin::text FROM t_things")}

    def bump_one(items):
        items[2]["n"] = 99

    things.update("Ann", bump_one)
    after = {r["id"]: r["xmin"] for r in db.fetch_all("SELECT id, xmin::text FROM t_things")}
    changed = {k for k in before if before[k] != after[k]}
    assert changed == {"2"}


def test_collection_refuses_duplicate_ids_and_non_records(things):
    with pytest.raises(ValueError, match="two records with id"):
        things.replace("Ann", [{"id": "x"}, {"id": "x"}])
    with pytest.raises(ValueError, match="must be an object"):
        things.replace("Ann", [{"id": "ok"}, "not a record"])
    assert things.items("Ann") == []  # nothing half-written


def test_collection_keeps_records_without_an_id_by_position(things):
    things.replace("Ann", [{"title": "no id"}, {"id": "7", "title": "has one"}])
    assert things.items("Ann") == [{"title": "no id"}, {"id": "7", "title": "has one"}]
    assert things.get("Ann", "7") == {"id": "7", "title": "has one"}


def test_unkeyed_collection_allows_repeated_ids(things):
    from services.store import collection as collection_module

    log = Collection("t_things", keyed=False)
    try:
        log.extend("Ann", [{"id": "same", "n": 1}, {"id": "same", "n": 2}])
        log.append("Ann", {"id": "same", "n": 3})
        assert [i["n"] for i in log.items("Ann")] == [1, 2, 3]
    finally:
        collection_module._registry.remove(log)


def test_list_doc_reads_and_writes_like_the_old_file():
    from services.store.tasks import TASKS

    assert TASKS.read("Ann") == {"tasks": []}
    assert not TASKS.exists("Ann")
    TASKS.write("Ann", {"tasks": [{"id": "1", "title": "a"}]})

    def add(doc):
        doc["tasks"].append({"id": "2", "title": "b"})
        return doc

    assert [t["id"] for t in TASKS.update("Ann", add)["tasks"]] == ["1", "2"]
    assert TASKS.read("Ann")["tasks"][1]["title"] == "b"
    assert TASKS.owners() == ["Ann"]


def test_collection_update_is_safe_under_concurrent_writers(things):
    def add(n):
        things.update("Ann", lambda items: items + [{"id": f"t{n}"}])

    threads = [threading.Thread(target=add, args=(n,)) for n in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(i["id"] for i in things.items("Ann")) == sorted(f"t{n}" for n in range(12))


def test_delete_owner_everywhere(things):
    things.append("Ann", {"id": "1"})
    things.append("Bo", {"id": "1"})
    delete_owner_everywhere("Ann")
    assert things.items("Ann") == [] and things.items("Bo") == [{"id": "1"}]


# --- importer ---------------------------------------------------------------


def test_import_copies_accounts_settings_and_system_state(brain):
    testkit.legacy_user(brain, "Mom", role="admin", id="u1", feature_role="member")
    testkit.legacy_user(brain, "Kid One", id="u2", disabled_modules=["finance"])
    auth = legacy.load_auth(brain)
    auth["settings"] = {"session_minutes": 60}
    auth["revoked_jtis"] = {
        "live": "2999-01-01T00:00:00+00:00",
        "dead": "2001-01-01T00:00:00+00:00",
        "junk": "not a date",
    }
    write_json(legacy.auth_file(brain), auth)
    legacy.mark_installed(brain, "notes", by="test")
    write_json(
        brain / "_system" / "audit_log.json",
        {
            "entries": [
                {
                    "id": "a1",
                    "at": "2026-10-01T10:00:00+00:00",
                    "actor": {"id": "u1", "name": "Mom"},
                    "action": "user.role_change",
                    "target": "Kid One",
                    "details": {"to": "member"},
                }
            ]
        },
    )
    write_json(
        brain / "USERS" / "Mom" / "push_subscription.json",
        {"endpoint": "https://push.example/abc", "keys": {}},  # the old single-object shape
    )
    kv.delete("installed_modules")  # the brain fixture's own installs: start as a real first boot

    assert importer.run(brain) == ALL_FAMILIES

    assert [u["name"] for u in auth_service.all_users()] == ["Mom", "Kid One"]
    kid = auth_service.get_user_by_name("Kid One")
    assert kid["id"] == "u2" and kid["disabled_modules"] == ["finance"]
    assert auth_service.admin_count() == 1
    assert auth_service.get_system_settings() == {"session_minutes": 60}
    assert auth_service.is_revoked("live")
    assert not auth_service.is_revoked("dead") and not auth_service.is_revoked("junk")
    assert mod_store_service.get_installed_ids() == {"notes"}
    from services import audit_log, push_service

    imported = [e for e in audit_log.list_entries() if e["action"] == "user.role_change"]
    assert [e["target"] for e in imported] == ["Kid One"]
    assert imported[0]["at"] == "2026-10-01T10:00:00+00:00"
    assert imported[0]["actor"] == {"id": "u1", "name": "Mom"}
    assert [s["endpoint"] for s in push_service.get_subscriptions("Mom")] == [
        "https://push.example/abc"
    ]
    counts = importer.state()["families"]["accounts"]["counts"]
    assert counts == {"users": 2, "revoked_tokens": 1, "push_devices": 1}


def test_import_runs_once(brain):
    testkit.legacy_user(brain, "Mom")
    assert importer.run(brain) == ALL_FAMILIES
    testkit.legacy_user(brain, "Late")  # a file change after the import is not picked up
    assert importer.run(brain) == []
    assert [u["name"] for u in auth_service.all_users()] == ["Mom"]


def test_import_of_a_fresh_install_is_empty_and_harmless(brain):
    assert importer.run(brain) == ALL_FAMILIES
    assert auth_service.all_users() == []


def test_import_is_all_or_nothing(brain):
    testkit.legacy_user(brain, "Sam", email="one@example.com")
    testkit.legacy_user(brain, "Sam", email="two@example.com")  # two accounts, one folder
    legacy.mark_installed(brain, "notes", by="test")
    kv.delete("installed_modules")
    with pytest.raises(importer.ImportFailed, match="share the same name"):
        importer.run(brain)
    assert auth_service.all_users() == []
    assert mod_store_service.get_installed_ids() == set()  # the system family rolled back too
    assert importer.state() == {"families": {}}


def test_startup_marks_locked_modules_installed(brain):
    kv.delete("installed_modules")
    added = mod_store_service.ensure_locked_installed()
    assert {"tasks", "chat", "dashboard"} <= set(added)
    assert mod_store_service.ensure_locked_installed() == []


def test_import_tasks_history_and_daily_override(brain):
    from services import task_service
    from services.store.tasks import DAILY_OVERRIDE_KEY, HISTORY

    testkit.legacy_user(brain, "Mom")
    tasks_dir = brain / "USERS" / "Mom" / "Tasks"
    write_json(
        tasks_dir / "tasks.json",
        {
            "tasks": [
                {"id": "t1", "title": "First", "status": "pending"},
                {"id": "t2", "title": "Second", "status": "done"},
                {"id": "t1", "title": "A twin the app could never reach", "status": "pending"},
                "junk",
            ]
        },
    )
    write_json(
        tasks_dir / "tasks_history.json",
        {"tasks": [{"id": "h", "title": "Done once"}, {"id": "h", "title": "Done again"}]},
    )
    write_json(tasks_dir / "daily_override.json", {"order": ["Health"], "date": "2026-11-30"})
    write_json(
        brain / "USERS" / "_household" / "Tasks" / "tasks.json",
        {"tasks": [{"id": "p1", "title": "Family chore", "status": "pending"}]},
    )
    # A folder with no account (and the long-removed team pool) is not imported.
    write_json(
        brain / "USERS" / "_team" / "Tasks" / "tasks.json",
        {"tasks": [{"id": "x", "title": "Old business task"}]},
    )

    importer.run(brain)

    assert [t["title"] for t in task_service.list_tasks("Mom")] == ["First", "Second"]
    assert [t["title"] for t in task_service.list_tasks("_household")] == ["Family chore"]
    assert task_service.list_tasks("_team") == []
    assert [t["title"] for t in HISTORY.items("Mom")] == ["Done once", "Done again"]
    assert user_kv.get("Mom", DAILY_OVERRIDE_KEY) == {"order": ["Health"], "date": "2026-11-30"}
    counts = importer.state()["families"]["tasks"]["counts"]
    assert counts == {
        "tasks": 3,
        "history": 2,
        "daily_overrides": 1,
        "skipped_duplicate_id": 1,
        "skipped_not_a_record": 1,
    }


def test_import_events_goals_progress_and_tags(brain):
    from module_packages.goals.backend import service as goals_service
    from services import events_service, tags_service
    from services.store.goals import PROGRESS_KEY

    testkit.legacy_user(brain, "Mom")
    home = brain / "USERS" / "Mom"
    write_json(
        home / "Calendar" / "events.json",
        {"events": [{"id": "e1", "title": "Dentist", "start_date": "2026-12-01"}]},
    )
    write_json(
        home / "Goals" / "goals.json",
        {"goals": [{"id": "g1", "title": "Run a 5k", "status": "pending", "parent_id": None}]},
    )
    write_json(
        home / "Goals" / "goal_progress_history.json",
        {"entries": [{"date": "2026-11-29", "pct_by_goal": {"g1": 40}}]},
    )
    write_json(home / "Tags" / "tags.json", {"tags": ["health", "family", 7]})
    write_json(
        brain / "USERS" / "_household" / "Calendar" / "events.json",
        {"events": [{"id": "pe", "title": "Family dinner", "start_date": "2026-12-02"}]},
    )

    importer.run(brain)

    assert [e["title"] for e in events_service.list_events("Mom")] == ["Dentist"]
    assert [e["title"] for e in events_service.list_events("_household")] == ["Family dinner"]
    assert [g["title"] for g in goals_service.list_goals("Mom")] == ["Run a 5k"]
    assert user_kv.get("Mom", PROGRESS_KEY)["entries"][0]["pct_by_goal"] == {"g1": 40}
    assert tags_service.get_tags("Mom") == ["health", "family"]
    families = importer.state()["families"]
    assert families["events"]["counts"] == {"events": 2}
    assert families["goals"]["counts"] == {"goals": 1, "progress_histories": 1}
    assert families["tags"]["counts"] == {"vocabularies": 1}


def test_import_inbox_dashboards_templates_and_pool_settings(brain):
    from services import (
        dashboard_templates_service,
        dashboards_service,
        profile_service,
        suggestions_service,
        trash_service,
    )

    testkit.legacy_user(brain, "Mom", role="admin")
    home = brain / "USERS" / "Mom"
    write_json(
        home / "notifications.json",
        {"notifications": [{"id": "n1", "title": "Hi", "body": "", "delivery": "in_app"}]},
    )
    write_json(home / "suggestions.json", {"daily_digest": {"enabled": False}})
    write_json(
        home / "Trash" / "trash.json",
        {
            "entries": [
                {
                    "id": "tr1",
                    "module": "tasks",
                    "record_type": "task",
                    "original_id": "t9",
                    "payload": {"id": "t9", "title": "Deleted task"},
                    "expires_at": "2999-01-01T00:00:00+00:00",
                }
            ]
        },
    )
    board = legacy.create_dashboard(brain, "Mom", "Mom", "Home", "🏠", [])
    write_json(
        home / "Dashboards" / "templates.json",
        {"templates": [{"id": "pt", "name": "Mine", "blocks": []}]},
    )
    write_json(
        brain / "_system" / "dashboard_templates.json",
        {"templates": [{"id": "gt", "name": "For everyone", "blocks": []}]},
    )
    write_json(brain / "USERS" / "_household" / "profile.json", {"priority_order": ["Family"]})

    importer.run(brain)

    assert [n["title"] for n in suggestions_service.get_notifications("Mom")] == ["Hi"]
    assert suggestions_service.get_config("Mom")["daily_digest"]["enabled"] is False
    from services.store.inbox import TRASH

    assert [e["original_id"] for e in TRASH.items("Mom")] == ["t9"]
    assert trash_service.purge_expired() == {}  # nothing expired, nothing lost
    assert [d["id"] for d in dashboards_service.list_dashboards("Mom")] == [board["id"]]
    assert dashboard_templates_service.get_template_by_id("gt")["name"] == "For everyone"
    assert dashboard_templates_service.get_template_by_id("pt")["name"] == "Mine"
    assert profile_service.get_priority_order("_household") == ["Family"]
    counts = importer.state()["families"]
    assert counts["inbox"]["counts"] == {"notifications": 1, "suggestion_settings": 1, "trash": 1}
    assert counts["dashboards"]["counts"] == {"dashboards": 1, "templates": 2, "pool_profiles": 1}


def test_import_agent_runs_pending_turns_and_chat_sessions(brain):
    from services import agent_service

    testkit.legacy_user(brain, "Mom")
    folder = brain / "USERS" / "Mom" / "agent"
    write_json(
        folder / "runs.json",
        {"runs": [{"id": "r1", "goal": "resumed"}, {"id": "r1", "goal": "paused"}]},
    )
    write_json(folder / "pending_turns.json", {"pending": [{"run_id": "r2", "chat_id": "c1"}]})
    write_json(
        folder / "chat_sessions.json",
        {"sessions": [{"chat_id": "c1", "title": "Newest"}, {"chat_id": "c0", "title": "Older"}]},
    )

    importer.run(brain)

    from services.store.agent import RUNS

    assert [r["goal"] for r in RUNS.items("Mom")] == ["resumed", "paused"]
    assert agent_service.load_pending_turn("Mom", "r2")["chat_id"] == "c1"
    assert [s["title"] for s in agent_service.load_sessions("Mom")] == ["Newest", "Older"]
    assert agent_service.upsert_session("Mom", "c0", title="Touched")["title"] == "Touched"
    assert [s["chat_id"] for s in agent_service.load_sessions("Mom")] == ["c0", "c1"]
    assert importer.state()["families"]["agent"]["counts"] == {
        "runs": 2,
        "pending_turns": 1,
        "chat_sessions": 2,
    }


def test_import_makes_pool_records_family_records_with_an_owner(brain):
    from services.store.scoped import FAMILY_STORE
    from services.store.tasks import TASKS

    testkit.legacy_user(brain, "Kid", id="u0")
    testkit.legacy_user(brain, "Mom", role="admin", id="u1")
    pool = brain / "USERS" / "_household" / "Tasks" / "tasks.json"
    write_json(
        pool,
        {
            "tasks": [
                {"id": "p1", "title": "Made by Kid", "created_by": "Kid"},
                {"id": "p2", "title": "Nobody's"},
                {"id": "dup", "title": "Pool copy"},
                {"title": "No id at all"},
            ]
        },
    )
    write_json(
        brain / "USERS" / "Kid" / "Tasks" / "tasks.json",
        {"tasks": [{"id": "dup", "title": "Kid's copy (first one wins)"}]},
    )

    importer.run(brain)

    family = {t["title"]: t for t in TASKS.items(FAMILY_STORE)}
    assert set(family) == {"Made by Kid", "Nobody's", "No id at all"}
    assert TASKS.rows.row("p1")["owner"] == "Kid"
    assert TASKS.rows.row("p2")["owner"] == "Mom"  # handed to the first admin
    assert TASKS.rows.row("p2")["scope"] == "family"
    assert [t["title"] for t in TASKS.items("Kid")] == ["Kid's copy (first one wins)"]
    counts = importer.state()["families"]["tasks"]["counts"]
    assert counts["tasks"] == 4
    assert counts["skipped_duplicate_id"] == 1 and counts["given_an_id"] == 1


def test_import_carries_old_household_references_over_to_family(brain):
    from services import api_key_service, dashboards_service

    testkit.legacy_user(
        brain,
        "Mom",
        role="admin",
        id="u1",
        disabled_modules=["household", "finance"],
        enabled_modules=["household"],
        shortcuts=["tasks", "household", "family"],
    )
    legacy.mark_installed(brain, "household", by="test")
    legacy.mark_installed(brain, "notes", by="test")
    legacy.create_dashboard(
        brain,
        "Mom",
        "Mom",
        "Home",
        "🏠",
        [
            {"id": "b1", "type": "pool_tasks", "config": {}},
            {"id": "b2", "type": "household_goals", "config": {}},
            {"id": "b3", "type": "nav_button", "config": {"to": "/household", "label": "Go"}},
            {"id": "b4", "type": "top3_tasks", "config": {}},
        ],
    )
    write_json(
        brain / "_system" / "api_keys.json",
        {
            "keys": [
                {
                    "id": "k1",
                    "kind": "mcp",
                    "user_id": "u1",
                    "grants": {"access": {"household": "write", "tasks": "read"}},
                    "proposed_grants": None,
                }
            ],
            "requests": [],
        },
    )
    kv.delete("installed_modules")

    importer.run(brain)

    mom = auth_service.get_user_by_name("Mom")
    assert mom["disabled_modules"] == ["family", "finance"]
    assert mom["enabled_modules"] == ["family"]
    assert mom["shortcuts"] == ["tasks", "family"]
    assert mod_store_service.get_installed_ids() == {"notes"}  # startup adds the always-on ones
    blocks = dashboards_service.list_dashboards("Mom")[0]["blocks"]
    assert [b["type"] for b in blocks] == [
        "family_tasks",
        "family_goals",
        "nav_button",
        "top3_tasks",
    ]
    assert blocks[2]["config"]["to"] == "/family"
    assert api_key_service.grants_of(api_key_service.get_key("k1"))["access"] == {
        "family": "write",
        "tasks": "read",
    }


def test_import_contacts_and_their_interactions(brain):
    from services import contacts_service
    from services.store.contacts import CONTACTS

    testkit.legacy_user(brain, "Mom", role="admin")
    write_json(
        brain / "USERS" / "Mom" / "Contacts" / "contacts.json",
        {"contacts": [{"id": "c1", "name": "Dr. Lee", "type": "person"}]},
    )
    write_json(
        brain / "USERS" / "_household" / "Contacts" / "contacts.json",
        {"contacts": [{"id": "s1", "name": "Mom", "type": "person", "self_of": "Mom"}]},
    )
    write_json(
        brain / "USERS" / "Mom" / "Contacts" / "interactions.json",
        {
            "interactions": [
                {"id": "i1", "contact_id": "c1", "summary": "Checkup", "date": "2026-03-01"},
                {
                    "id": "i2",
                    "contact_id": "c1",
                    "type": "call",
                    "summary": "Results",
                    "date": "2026-03-05",
                    "follow_up": "2026-04-01",
                },
                {"id": "i3", "contact_id": "gone", "summary": "Lost"},
            ]
        },
    )
    write_json(brain / "_system" / "contact_fields.json", {"fields": [{"key": "x", "label": "X"}]})

    importer.run(brain)

    assert [c["name"] for c in contacts_service.list_contacts("Mom")] == ["Dr. Lee"]
    assert contacts_service.get_self_contact("Mom")["id"] == "s1"
    assert (
        CONTACTS.rows.row("s1")["owner"] == "Mom" and CONTACTS.rows.row("s1")["scope"] == "family"
    )
    assert importer.state()["families"]["contacts"]["counts"] == {
        "contacts": 2,
        "interactions": 3,
        "custom_fields": 1,
    }
    # The interactions log became notes on the profile page, the open
    # follow-up a task (contacts_cleanup, family rework 5c).
    from services import profiles_service, task_service

    page = profiles_service.page_file("Mom", "c1").read_text()
    assert "- 2026-03-01: Checkup\n- 2026-03-05: (call) Results (follow up 2026-04-01)" in page
    follow = [t for t in task_service.list_tasks("Mom") if t["title"] == "Follow up with Dr. Lee"]
    assert [t["due_date"] for t in follow] == ["2026-04-01"]
    assert importer.state()["families"]["contacts_cleanup"]["counts"] == {
        "notes": 2,
        "tasks": 1,
        "orphaned": 1,
    }


def test_import_turns_contact_shares_into_mine_or_family_without_widening(brain):
    from services import contacts_service

    testkit.legacy_user(brain, "Mom", role="admin")
    write_json(
        brain / "USERS" / "Mom" / "Contacts" / "contacts.json",
        {
            "contacts": [
                {"id": "c1", "name": "Dentist", "shared_with": [{"target": "household"}]},
                {"id": "c2", "name": "Therapist", "shared_with": [{"target": "Dad"}]},
                {"id": "c3", "name": "Mine", "shared_with": []},
            ]
        },
    )

    importer.run(brain)

    assert contacts_service.get_contact("_household", "c1")["name"] == "Dentist"
    assert {c["id"] for c in contacts_service.list_contacts("Mom")} == {"c2", "c3"}
    counts = importer.state()["families"]["contacts"]["counts"]
    assert counts["made_family"] == 1 and counts["unshared"] == 1


def test_import_turns_home_money_into_cents(brain):
    from module_packages.homes.backend import service as homes_service

    testkit.legacy_user(brain, "Mom", role="admin")
    write_json(
        brain / "USERS" / "Mom" / "Homes" / "homes.json",
        {
            "homes": [
                {
                    "id": "h1",
                    "name": "Main",
                    "ownership_type": "rent",
                    "rent": {"monthly_rent": 1617.5, "landlord_name": "Bo"},
                    "own": None,
                }
            ]
        },
    )

    importer.run(brain)

    rent = homes_service.get_home("Mom", "h1")["rent"]
    assert rent == {"monthly_rent_cents": 161750, "landlord_name": "Bo"}


def test_import_money_books_and_their_records(brain):
    from services import finance_service
    from services.store import finance_docs

    testkit.legacy_user(brain, "Mom", role="admin")
    folder = brain / "USERS" / "Mom" / "Finance"
    write_json(folder / "books.json", {"books": [{"id": "b1", "name": "Home", "accounts": []}]})
    write_json(folder / "prefs.json", {"last_book_id": "b1"})
    write_json(
        folder / "books" / "b1" / "transactions_2026.json",
        {"transactions": [{"id": "t1", "date": "2026-01-02", "amount_cents": -500}]},
    )
    write_json(folder / "books" / "b1" / "budgets.json", {"budgets": []})
    receipt = folder / "books" / "b1" / "receipts" / "t1.jpg"
    receipt.parent.mkdir(parents=True)
    receipt.write_bytes(b"jpg")

    importer.run(brain)

    assert [b["name"] for b in finance_service.list_books("Mom")] == ["Home"]
    assert {"budgets", "transactions_2026"} <= set(finance_docs.names("Mom", "b1"))
    _txs, total = finance_service.list_transactions("Mom", "b1")
    assert total == 1
    assert receipt.exists()  # receipts stay files
    counts = importer.state()["families"]["finance"]["counts"]
    # The file-era migrations give a book its empty rules/recurring/planned files first.
    assert counts["books"] == 1 and counts["transactions"] == 1 and counts["documents"] >= 2


def test_the_first_import_archives_the_brain_and_logs_counts(brain):
    import tarfile

    from services.file_service import read_json

    testkit.legacy_user(brain, "Mom")
    write_json(
        brain / "USERS" / "Mom" / "Tasks" / "tasks.json", {"tasks": [{"id": "t1", "title": "A"}]}
    )

    importer.run(brain)

    archives = list((brain / "_backups").glob("pre-database-*.tar.gz"))
    assert len(archives) == 1
    with tarfile.open(archives[0]) as tar:
        names = tar.getnames()
    assert "brain/USERS/Mom/Tasks/tasks.json" in names
    assert not any("_backups" in n.split("/")[1:2] for n in names)
    log = read_json(brain / "_system" / "db_import_log.json")
    assert log["runs"][-1]["ok"] is True
    assert log["runs"][-1]["families"]["tasks"]["tasks"] == 1


def test_a_fresh_install_makes_no_archive(brain):
    importer.run(brain)
    assert not (brain / "_backups").exists()


def test_a_failed_import_is_logged(brain):
    from services.file_service import read_json

    testkit.legacy_user(brain, "Sam", email="one@example.com")
    testkit.legacy_user(brain, "Sam", email="two@example.com")
    with pytest.raises(importer.ImportFailed):
        importer.run(brain)
    log = read_json(brain / "_system" / "db_import_log.json")
    assert log["runs"][-1]["ok"] is False and "same name" in log["runs"][-1]["error"]
