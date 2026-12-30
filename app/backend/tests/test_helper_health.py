"""Helper (Guest) Health section: member picker enforced on every health route, no asking (a parent's tick works at once), Elora once, Added-by."""

import pytest

from services import auth_service, helper_sections
from services.file_service import read_json  # noqa: F401  (keeps the same fixtures importable)

from tests.test_helper_accounts import _helper_client, app_client, parent  # noqa: F401

D = "/api/v1/daily"
# every health route a helper could be handed, with the person it is about
BABY_ROUTES = [("GET", f"{D}/baby/health"), ("GET", f"{D}/baby/health/records"), ("GET", f"{D}/baby/growth"),
               ("GET", f"{D}/baby/vaccines"), ("GET", f"{D}/baby/timeline"), ("GET", f"{D}/baby/medicine-plans"),
               ("POST", f"{D}/baby/health/temp")]


def member_routes(name):
    return [("GET", f"{D}/member/{name}/timeline"), ("GET", f"{D}/member/{name}/medicines"),
            ("POST", f"{D}/member/{name}/health/vitals"), ("POST", f"{D}/member/{name}/medicines/plans")]


@pytest.fixture()
def dad(parent):
    return auth_service.create_user("dad@example.com", "password123", "Dad", role="admin")


def _codes(c, routes):
    return {(m, p): c.request(m, p, json={}).status_code for m, p in routes}


def test_health_off_everything_403(app_client, parent, dad):
    _, c = _helper_client(app_client, parent, ["baby_care"])
    for code in _codes(c, BABY_ROUTES + member_routes("Dad") + [("GET", f"{D}/member")]).values():
        assert code == 403
    # picks alone do nothing while the section is off
    user = auth_service.get_user_by_name("Gran")
    helper_sections.set_health_members(user["id"], ["baby", "Dad"])
    for code in _codes(c, BABY_ROUTES + member_routes("Dad")).values():
        assert code == 403


def test_only_picked_members(app_client, parent, dad):
    user, c = _helper_client(app_client, parent, ["health"])
    helper_sections.set_health_members(user["id"], ["baby"])
    for (m, p), code in _codes(c, BABY_ROUTES).items():
        assert code != 403, (m, p)
    r = c.post(f"{D}/baby/health/temp", json={"value": 99.1})
    assert r.status_code == 200, r.text
    assert r.json()["added_by"] == "Added by Gran"
    # everyone else is refused on every route, whatever the name spelling
    for name in ("Dad", "dad", "Mom", "me"):
        for (m, p), code in _codes(c, member_routes(name)).items():
            assert code == 403, (m, p)
    # the picker list only holds the picked person
    assert [x["member"] for x in c.get(f"{D}/member").json()["members"]] == ["baby"]
    # no edit, hide or sleep even for a picked person; baby_care routes stay closed
    for m, p in [("PATCH", f"{D}/baby/health/records/x"), ("POST", f"{D}/baby/health/records/x/hide"),
                 ("GET", f"{D}/sleep/baby"), ("POST", f"{D}/baby/entries"), ("GET", f"{D}/baby/profile")]:
        assert c.request(m, p, json={"allow": True}).status_code == 403, (m, p)


def test_parent_grant_works_at_once_no_consent_step(app_client, parent, dad):
    """Owner 2026-12-29: family-only. A parent ticks Dad for the helper and it works immediately; Dad is never asked."""
    user, c = _helper_client(app_client, parent, ["health"])
    # no grant yet: closed
    assert c.get(f"{D}/member/Dad/timeline").status_code == 403
    assert c.post(f"{D}/member/Dad/health/vitals", json={"sys": 120, "dia": 80}).status_code == 403
    helper_sections.set_health_members(user["id"], ["baby", "Dad"])  # the one grant; Dad does nothing
    assert [x["member"] for x in c.get(f"{D}/member").json()["members"]] == ["baby", "Dad"]
    r = c.post(f"{D}/member/Dad/health/vitals", json={"sys": 120, "dia": 80})
    assert r.status_code == 200, r.text
    rows = c.get(f"{D}/member/Dad/timeline").json()["rows"]
    assert any(x.get("added_by") == "Added by Gran" for x in rows)
    # Mom was never picked: still closed
    assert c.get(f"{D}/member/Mom/timeline").status_code == 403
    # nothing in the picker waits on anyone, and the old switch routes are gone
    assert all("consent" not in m for m in helper_sections.pickable_members())
    assert c.put(f"{D}/member/helper-health", json={"allow": True}).status_code in (403, 404, 405)


def test_elora_shows_once_even_with_her_own_account(app_client, parent, dad):
    """Elora has a no-login member account AND the 'baby' entry: the picker must list her one time."""
    auth_service.create_member_no_login("Elora")
    names = [m["name"] for m in helper_sections.pickable_members()]
    assert names.count("Elora") == 1 and [m["id"] for m in helper_sections.pickable_members()].count("baby") == 1
    user, _ = _helper_client(app_client, parent, ["health"])
    # ticking by the account name or by 'baby' ends up as one entry
    assert helper_sections.set_health_members(user["id"], ["baby", "baby"])["health_members"] == ["baby"]
    # her account name is the same person: it points at the baby too (no second entry)
    assert helper_sections.set_health_members(user["id"], ["Elora"])["health_members"] == ["baby"]


def test_parent_screen_picker_api(app_client, parent, dad):
    user, _ = _helper_client(app_client, parent, ["health"])
    from tests.test_helper_accounts import _login
    from fastapi.testclient import TestClient

    p = _login(TestClient(app_client.app, base_url="https://testserver"), "mom@example.com", "password123")
    data = p.get("/api/v1/auth/admin/helpers").json()
    assert {m["id"] for m in data["members"]} >= {"baby", "Mom", "Dad"}
    assert any(s["id"] == "health" and s["built"] for s in data["sections"])
    assert p.put(f"/api/v1/auth/admin/helpers/{user['id']}/health-members", json={"members": ["baby", "Dad"]}).status_code == 200
    assert p.put(f"/api/v1/auth/admin/helpers/{user['id']}/health-members", json={"members": ["Nobody"]}).status_code == 400
    h = [x for x in p.get("/api/v1/auth/admin/helpers").json()["helpers"] if x["id"] == user["id"]][0]
    assert h["health_members"] == ["baby", "Dad"]


def test_guest_cannot_ask_for_hidden_records(app_client, parent, monkeypatch):
    """Leak 1: include_hidden=true is forced off for a helper on every route that takes it."""
    from module_packages.daily.backend import baby_health, baby_medical

    seen = {}
    monkeypatch.setattr(baby_health, "list_records", lambda t, h, lim: seen.setdefault("records", h) or {"rows": [], "total": 0})
    real = baby_medical.timeline

    def spy(user, kinds, daily, include_hidden, limit, before):
        seen.setdefault("timeline", []).append(include_hidden)
        return real(user, kinds, daily, False, limit, before)

    monkeypatch.setattr(baby_medical, "timeline", spy)
    user, c = _helper_client(app_client, parent, ["health"])
    helper_sections.set_health_members(user["id"], ["baby"])
    assert c.get(f"{D}/baby/health/records?include_hidden=true").status_code == 200
    assert c.get(f"{D}/baby/timeline?include_hidden=true").status_code == 200
    assert c.get(f"{D}/member/baby/timeline?include_hidden=true").status_code == 200
    assert seen["records"] is False
    assert seen["timeline"] == [False, False]


def test_guest_health_only_gets_no_daily_rows(app_client, parent, monkeypatch):
    """Leak 2: daily=true (feeds, diapers, sleep) is forced off for a helper who only has Health."""
    from module_packages.daily.backend import baby_medical

    seen = []
    real = baby_medical.timeline

    def spy(user, kinds, daily, include_hidden, limit, before):
        seen.append(daily)
        return real(user, kinds, daily, include_hidden, limit, before)

    monkeypatch.setattr(baby_medical, "timeline", spy)
    user, c = _helper_client(app_client, parent, ["health"])
    helper_sections.set_health_members(user["id"], ["baby"])
    assert c.get(f"{D}/baby/timeline?daily=true").status_code == 200
    assert seen == [False]


def test_tabs_follow_switched_on_sections(app_client, parent):
    """The Guest's tab bar is built from /auth/me helper.sections: only what is on, nothing she is denied."""
    user, c = _helper_client(app_client, parent, ["baby_care", "health"])
    assert c.get("/api/v1/auth/me").json()["helper"]["sections"] == ["baby_care", "health"]
    helper_sections.set_sections(user["id"], ["health"])
    assert c.get("/api/v1/auth/me").json()["helper"]["sections"] == ["health"]
    # her one tab works, the section she lost is refused, and a page outside her tabs is refused
    assert c.get(f"{D}/baby/summary").status_code == 403
    assert c.get("/api/v1/tasks").status_code == 403


def test_old_elora_tick_points_at_baby():
    """An old helper tick stored under 'Elora' means the baby records, same names the picker hides."""
    for raw in ("Elora", " elora ", "baby", "The Baby"):
        assert helper_sections._norm_member(raw) == helper_sections.BABY
    assert helper_sections._norm_member("Dad") == "dad"
