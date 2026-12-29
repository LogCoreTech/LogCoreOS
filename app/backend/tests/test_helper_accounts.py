"""Helper (Guest) accounts: deny by default, sections, invite link, switch off, migration."""

import pytest
from fastapi.testclient import TestClient

from migrations import runner
from services import auth_service, helper_sections
from services.file_service import read_json


@pytest.fixture()
def app_client(brain):
    import main
    from services import rate_limiter

    rate_limiter._hits.clear()
    from module_registry import register_routers

    if not getattr(main.app.state, "_helper_test_mounted", False):
        register_routers(main.app)  # the app's lifespan does this at boot
        main.app.state._helper_test_mounted = True
    return TestClient(main.app, base_url="https://testserver")


@pytest.fixture()
def parent(brain):
    return auth_service.create_user("mom@example.com", "password123", "Mom", role="admin")


def _login(client, email, password):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return client


def _helper_client(app_client, parent, sections=(), name="Gran"):
    user, token = helper_sections.create_helper(name, parent)
    helper_sections.accept_invite(token, "gran@example.com", "granpass123")
    if sections:
        helper_sections.set_sections(user["id"], list(sections))
    c = TestClient(app_client.app, base_url="https://testserver")
    return user, _login(c, "gran@example.com", "granpass123")


def test_registry_texts_and_unknown_section(parent):
    for sid, s in helper_sections.SECTIONS.items():
        assert s["covers"] and s["can_do"] and s["title"], sid
    user, _ = helper_sections.create_helper("Gran", parent)
    with pytest.raises(ValueError):
        helper_sections.set_sections(user["id"], ["nope"])
    with pytest.raises(ValueError):  # listed but not built yet
        helper_sections.set_sections(user["id"], ["food"])


def test_no_sections_every_route_refused(app_client, parent):
    _, c = _helper_client(app_client, parent)
    paths = [("GET", "/api/v1/today"), ("GET", "/api/v1/daily/baby"), ("POST", "/api/v1/daily/baby/entries"),
             ("GET", "/api/v1/daily/baby/health"), ("GET", "/api/v1/daily/baby/profile"),
             ("GET", "/api/v1/family"), ("GET", "/api/v1/brain/tree"), ("GET", "/api/v1/search"),
             ("GET", "/api/v1/auth/admin/helpers"), ("GET", "/api/v1/auth/admin/users"),
             ("POST", "/api/v1/mcp"), ("GET", "/api/v1/auth/api-keys"), ("GET", "/api/v1/notes")]
    for m, p in paths:
        assert c.request(m, p, json={}).status_code == 403, (m, p)
    # the app's own route table: nothing under /api except the always-allowed list gets through
    import main

    ok = {"/api/v1/auth/me", "/api/v1/auth/logout", "/api/v1/auth/me/password"}
    for route in main.app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/") or "{" in path or path in ok or path.startswith("/api/v1/health"):
            continue
        for m in getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}:
            if path.startswith("/api/v1/auth/helper-invite") or path in ("/api/v1/auth/login", "/api/v1/auth/token"):
                continue
            assert c.request(m, path, json={}).status_code == 403, (m, path)
    assert c.get("/api/v1/auth/me").json()["helper"] == {"sections": [], "titles": {}}


def test_baby_care_only_opens_baby_log(app_client, parent):
    user, c = _helper_client(app_client, parent, ["baby_care"])
    me = c.get("/api/v1/auth/me").json()
    assert me["helper"]["sections"] == ["baby_care"] and "daily" not in me["disabled_modules"]
    r = c.post("/api/v1/daily/baby/entries", json={"kind": "diaper", "diaper": "wet"})
    assert r.status_code == 200, r.text
    assert r.json()["by"] == "Gran"  # Added-by
    assert c.get("/api/v1/daily/baby/entries").status_code == 200
    assert c.get("/api/v1/daily/baby").status_code == 200
    for m, p in [("GET", "/api/v1/daily/baby/health"), ("GET", "/api/v1/daily/baby/profile"),
                 ("GET", "/api/v1/daily/baby/growth"), ("GET", "/api/v1/daily/baby/export"),
                 ("GET", "/api/v1/daily/baby/timeline"), ("GET", "/api/v1/daily"),
                 ("POST", "/api/v1/daily/baby/entries/abc/hide"), ("PATCH", "/api/v1/daily/baby/entries/abc"),
                 ("GET", "/api/v1/daily/baby/report"), ("GET", "/api/v1/tasks")]:
        assert c.request(m, p, json={}).status_code == 403, (m, p)


def test_second_check_inside_route_without_section(brain, parent):
    from module_packages.daily.backend import baby

    user, _ = helper_sections.create_helper("Gran", parent)
    u = auth_service.get_user_by_id(user["id"])
    with pytest.raises(ValueError):
        baby.add_entry(u, "diaper", diaper="wet")


def test_switch_off_refuses_login_and_keeps_entries(app_client, parent):
    user, c = _helper_client(app_client, parent, ["baby_care"])
    assert c.post("/api/v1/daily/baby/entries", json={"kind": "diaper", "diaper": "wet"}).status_code == 200
    helper_sections.set_active(user["id"], False)
    assert c.get("/api/v1/daily/baby").status_code in (401, 403)
    fresh = TestClient(app_client.app, base_url="https://testserver")
    assert fresh.post("/api/v1/auth/login", json={"email": "gran@example.com", "password": "granpass123"}).status_code == 401
    from module_packages.daily.backend import baby

    assert any(e["by"] == "Gran" for e in baby._load())  # kept
    helper_sections.set_active(user["id"], True)
    assert _login(TestClient(app_client.app, base_url="https://testserver"), "gran@example.com", "granpass123")


def test_invite_single_use_and_cannot_make_a_parent(app_client, parent):
    user, token = helper_sections.create_helper("Gran", parent)
    c = TestClient(app_client.app, base_url="https://testserver")
    assert c.get(f"/api/v1/auth/helper-invite/{token}").json() == {"name": "Gran", "can_rename": True}
    assert c.post("/api/v1/auth/helper-invite/wrong", json={"email": "a@example.com", "password": "password123"}).status_code == 400
    assert c.post(f"/api/v1/auth/helper-invite/{token}", json={"email": "a@example.com", "password": "short"}).status_code == 422
    assert c.post(f"/api/v1/auth/helper-invite/{token}", json={"email": "a@example.com", "password": "password123"}).status_code == 200
    assert c.post(f"/api/v1/auth/helper-invite/{token}", json={"email": "b@example.com", "password": "password123"}).status_code == 400
    u = auth_service.get_user_by_id(user["id"])
    assert u["role"] == "guest" and u["feature_role"] == "guest"
    assert "hash" not in str(u.get("helper_invite") or "") or token not in str(u)
    # a new link replaces the old one
    t2 = helper_sections.new_invite(user["id"], parent)
    assert helper_sections.find_by_invite(token) is None and helper_sections.find_by_invite(t2)


def test_parent_screen_api_and_kid_cannot(app_client, parent):
    c = _login(TestClient(app_client.app, base_url="https://testserver"), "mom@example.com", "password123")
    r = c.post("/api/v1/auth/admin/helpers", json={"name": "Aunt Sue"})
    assert r.status_code == 201 and r.json()["invite_path"].startswith("/invite/")
    uid = r.json()["id"]
    assert c.put(f"/api/v1/auth/admin/helpers/{uid}/sections", json={"sections": ["baby_care"]}).status_code == 200
    assert c.put(f"/api/v1/auth/admin/helpers/{uid}/sections", json={"sections": ["bogus"]}).status_code == 400
    h = c.get("/api/v1/auth/admin/helpers").json()
    assert h["helpers"][0]["sections"] == ["baby_care"] and len(h["sections"]) == 5
    kid = auth_service.create_user("kid@example.com", "password123", "Kid")
    auth_service.update_user(kid["id"], {"feature_role": "kid"})
    k = _login(TestClient(app_client.app, base_url="https://testserver"), "kid@example.com", "password123")
    assert k.get("/api/v1/auth/admin/helpers").status_code == 403


def test_migration_counts_existing_guests(brain, parent):
    g1 = auth_service.create_user("g1@example.com", "password123", "G One")
    auth_service.update_user(g1["id"], {"feature_role": "guest"})
    g2 = auth_service.create_user("g2@example.com", "password123", "G Two", role="guest")
    auth_service.update_user(g2["id"], {"enabled_modules": ["notes"], "helper_sections": ["baby_care"]})
    runner.m040_helper_sections(brain)
    assert read_json(brain / "_system" / "helper_migration.json")["guests_found"] == 2
    for gid in (g1["id"], g2["id"]):
        u = auth_service.get_user_by_id(gid)
        assert u["helper_sections"] == [] and u["enabled_modules"] == []
    assert auth_service.get_user_by_id(parent["id"]).get("helper_sections") is None


def test_access_overview_and_stop_all(app_client, parent):
    """One Sharing & Access page: helpers + activity, and one Stop all access that keeps what they logged."""
    from module_packages.daily.backend import baby

    helper_c = _helper_client(app_client, parent, sections=("baby_care",))[1]
    helper = next(h for h in helper_sections.list_helpers() if h["name"] == "Gran")
    baby.add_entry(auth_service.get_user_by_id(helper["id"]), "diaper", diaper="wet")
    admin = TestClient(app_client.app, base_url="https://testserver")
    _login(admin, "mom@example.com", "password123")
    r = admin.get("/api/v1/auth/admin/access-overview")
    assert r.status_code == 200
    body = r.json()
    assert [h["name"] for h in body["helpers"]] == ["Gran"] and body["helpers"][0]["active"] is True
    assert any(a["who"] == "Gran" and "diaper" in a["text"] for a in body["activity"])
    assert helper_c.get("/api/v1/auth/admin/access-overview").status_code in (401, 403)  # a helper can't open it
    r = admin.post(f"/api/v1/auth/admin/helpers/{helper['id']}/stop-all")
    assert r.status_code == 200 and r.json()["active"] is False
    after = next(h for h in helper_sections.list_helpers() if h["id"] == helper["id"])
    assert after["active"] is False and after["sections"] == ["baby_care"]  # ticks kept, sign-in off
    assert any(x["by"] == "Gran" for x in baby._load())  # entries stay
    assert admin.post("/api/v1/auth/admin/helpers/nope/stop-all").status_code == 400
