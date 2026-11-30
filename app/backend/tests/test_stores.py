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


def test_collection_refuses_missing_and_duplicate_ids(things):
    with pytest.raises(ValueError, match="needs an 'id'"):
        things.replace("Ann", [{"title": "no id"}])
    with pytest.raises(ValueError, match="two records with id"):
        things.replace("Ann", [{"id": "x"}, {"id": "x"}])
    assert things.items("Ann") == []  # nothing half-written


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

    assert importer.run(brain) == ["system", "accounts"]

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
    assert importer.run(brain) == ["system", "accounts"]
    testkit.legacy_user(brain, "Late")  # a file change after the import is not picked up
    assert importer.run(brain) == []
    assert [u["name"] for u in auth_service.all_users()] == ["Mom"]


def test_import_of_a_fresh_install_is_empty_and_harmless(brain):
    assert importer.run(brain) == ["system", "accounts"]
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
