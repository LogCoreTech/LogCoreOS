"""Health ingest: token auth, validation, dedupe, nothing deleted, raw kept,
summary, the Character Panel ring feed and the read-only MCP tool."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from module_packages.character.backend import panel
from module_packages.health.backend import agent_tools, store
from module_packages.health.backend.router import router
from routers.auth import get_current_user
from services import auth_service, contacts_service
from services.store import user_kv

NOW = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)  # noon in Chicago


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def ben(brain, anna):
    return auth_service.create_user("ben@example.com", "password123", "Ben", role="member", timezone="America/Chicago")


def _app(user=None):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/health")
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: {**user, "disabled_modules": []}
    return TestClient(app)


def _hdr(token):
    return {"Authorization": f"Bearer {token}"}


def _tok(member="Anna"):
    return store.create_token(member, "Watch", member)["token"]


R = lambda **k: {"type": "heart_rate", "value": 72, "unit": "bpm", "start": "2026-12-25T10:00:00-06:00", "end": "2026-12-25T10:00:00-06:00", "source": "Apple Watch", **k}


def test_ingest_needs_a_valid_token(anna):
    c = _app()
    assert c.post("/api/v1/health/ingest", json=[R()]).status_code == 401
    assert c.post("/api/v1/health/ingest", json=[R()], headers=_hdr("lchealth_abcd1234_nope")).status_code == 401
    assert c.post("/api/v1/health/ingest", json=[R()], headers=_hdr("lcos_x_y")).status_code == 401
    t = _tok()
    r = c.post("/api/v1/health/ingest", json=[R()], headers=_hdr(t))
    assert r.status_code == 200 and r.json()["stored"] == 1


def test_token_is_stored_hashed_and_shows_once(anna):
    made = store.create_token("Anna", "Watch", "Anna")
    assert made["token"].startswith("lchealth_")
    raw = str(user_kv.get("Anna", store.KEY_TOKENS))
    secret = made["token"].split("_", 2)[2]
    assert secret not in raw and made["token"] not in raw
    assert "token" not in store.list_tokens("Anna")[0] and "hash" not in store.list_tokens("Anna")[0]


def test_revoked_token_stops_working_but_is_kept(anna):
    made = store.create_token("Anna", "Watch", "Anna")
    c = _app()
    assert c.post("/api/v1/health/ingest", json=[R()], headers=_hdr(made["token"])).status_code == 200
    store.revoke_token("Anna", made["id"], "Anna")
    assert c.post("/api/v1/health/ingest", json=[R(value=80)], headers=_hdr(made["token"])).status_code == 401
    kept = store.list_tokens("Anna")
    assert len(kept) == 1 and kept[0]["revoked_at"]


def test_readings_land_on_the_token_owner_only(anna, ben):
    c = _app()
    c.post("/api/v1/health/ingest", json=[R()], headers=_hdr(_tok("Ben")))
    assert store.summary("Ben", NOW)["has_data"] and not store.summary("Anna", NOW)["has_data"]


def test_dedupe_on_type_start_end_and_raw_is_kept(anna):
    c = _app()
    t = _tok()
    body = {"readings": [R(), R(value=99), R(start="2026-12-25T10:05:00-06:00", end="2026-12-25T10:05:00-06:00")]}
    r = c.post("/api/v1/health/ingest", json=body, headers=_hdr(t)).json()
    assert (r["received"], r["stored"], r["duplicates"]) == (3, 2, 1)
    again = c.post("/api/v1/health/ingest", json=body, headers=_hdr(t)).json()
    assert again["stored"] == 0 and again["duplicates"] == 3
    rows = store.readings_between("Anna", datetime(2026, 12, 25, tzinfo=timezone.utc), datetime(2026, 12, 26, tzinfo=timezone.utc))
    assert len(rows) == 2 and rows[0]["value"] == 72  # first one wins, nothing overwritten
    raw = user_kv.get("Anna", f"health:raw:{datetime.now(timezone.utc).date().isoformat()}")
    assert len(raw) == 2 and raw[0]["payload"] == body  # every payload kept, even the all-duplicate one


def test_validation_rejects_bad_items_and_keeps_good_ones(anna):
    c = _app()
    t = _tok()
    bad = [R(type="blood_sugar"), R(value="abc"), R(value=999), R(end="2026-12-25T09:00:00-06:00"), R(start="yesterday"), "x",
           R(start="2026-12-25T11:00:00-06:00", end="2026-12-25T11:00:00-06:00")]
    r = c.post("/api/v1/health/ingest", json=bad, headers=_hdr(t)).json()
    assert r["stored"] == 1 and len(r["rejected"]) == 6
    assert {x["index"] for x in r["rejected"]} == {0, 1, 2, 3, 4, 5}
    assert c.post("/api/v1/health/ingest", json={"nope": 1}, headers=_hdr(t)).status_code == 422
    assert c.post("/api/v1/health/ingest", data="not json", headers=_hdr(t)).status_code == 422
    # even the rejected payload is kept raw
    raw = user_kv.get("Anna", f"health:raw:{datetime.now(timezone.utc).date().isoformat()}")
    assert raw[0]["payload"] == bad


def test_sleep_stage_names_and_overlap_do_not_double_count(anna):
    items = [
        {"type": "sleep", "value": "Core", "start": "2026-12-24T22:00:00-06:00", "end": "2026-12-25T02:00:00-06:00", "source": "Watch"},
        {"type": "sleep", "value": "REM", "start": "2026-12-25T02:00:00-06:00", "end": "2026-12-25T05:00:00-06:00", "source": "Watch"},
        {"type": "sleep", "value": "Awake", "start": "2026-12-25T05:00:00-06:00", "end": "2026-12-25T05:30:00-06:00", "source": "Watch"},
        {"type": "sleep", "value": "Asleep", "start": "2026-12-24T23:00:00-06:00", "end": "2026-12-25T01:00:00-06:00", "source": "Phone"},
    ]
    store.ingest("Anna", items)
    assert store.summary("Anna", NOW)["sleep_minutes_last_night"] == 7 * 60  # 22:00-05:00, awake excluded, phone overlap merged


def test_steps_take_the_biggest_source_not_the_sum(anna):
    items = [{"type": "steps", "value": v, "start": f"2026-12-25T0{h}:00:00-06:00", "end": f"2026-12-25T0{h}:30:00-06:00", "source": s}
             for h, v, s in ((7, 1000, "Watch"), (8, 2000, "Watch"), (7, 2500, "iPhone"))]
    store.ingest("Anna", items)
    assert store.summary("Anna", NOW)["steps_today"] == 3000


def test_spo2_fraction_is_percent_and_naive_times_use_member_clock(anna):
    store.ingest("Anna", [{"type": "spo2", "value": 0.97, "start": "2026-12-25T10:00:00"}])
    s = store.summary("Anna", NOW)
    assert s["spo2_latest"]["value"] == 97 and s["spo2_latest"]["at"].startswith("2026-12-25T16:00")  # 10:00 Chicago


def test_tokens_member_or_parent_only(anna, ben):
    ben_c = _app(ben)
    made = ben_c.post("/api/v1/health/tokens", json={"name": "Ben watch"}).json()
    assert made["token"].startswith("lchealth_") and made["created_by"] == "Ben"
    assert ben_c.post("/api/v1/health/tokens?member=Anna", json={}).status_code == 403
    anna_c = _app(anna)
    mine = anna_c.get("/api/v1/health/tokens?member=Ben").json()["tokens"]
    assert len(mine) == 1 and "token" not in mine[0]
    assert anna_c.delete(f"/api/v1/health/tokens/{made['id']}?member=Ben").status_code == 200
    assert anna_c.delete("/api/v1/health/tokens/zzzz?member=Ben").status_code == 404
    assert anna_c.get("/api/v1/health/summary?member=Nobody").status_code == 404
    assert ben_c.get("/api/v1/health/summary?member=Anna").status_code == 403


def test_rings_use_readings_and_drop_streak_fallback_only_then(anna):
    c = contacts_service.get_self_contact("Anna", create_if_missing=True)
    contacts_service.update_contact(contacts_service.POOL_HOUSEHOLD, c["id"], {"birthday": "1990-06-01"})
    base = panel.build(anna, NOW)
    assert not any(r["key"] in ("sleep", "steps", "heart") for r in base["rings"])  # no readings: as before
    store.ingest("Anna", [
        {"type": "sleep", "value": "Core", "start": "2026-12-24T23:00:00-06:00", "end": "2026-12-25T06:00:00-06:00", "source": "W"},
        {"type": "steps", "value": 5000, "start": "2026-12-25T08:00:00-06:00", "end": "2026-12-25T09:00:00-06:00", "source": "W"},
        {"type": "heart_rate", "value": 64, "start": "2026-12-25T09:00:00-06:00", "end": "2026-12-25T09:00:00-06:00", "source": "W"},
        {"type": "heart_rate", "value": 80, "start": "2026-12-25T10:00:00-06:00", "end": "2026-12-25T10:00:00-06:00", "source": "W"},
    ])
    rings = {r["key"]: r for r in panel.build(anna, NOW)["rings"]}
    assert rings["sleep"]["value"] == "7.0h" and 0.87 < rings["sleep"]["frac"] < 0.88
    assert rings["steps"]["value"] == "5,000" and rings["steps"]["frac"] == 0.5
    assert rings["heart"]["value"] == "72" and rings["heart"]["sub"] == "avg bpm today"
    assert not any(k.startswith("habit-") for k in rings)  # streaks only when there are no readings
    assert len(rings) <= 4


def test_readings_never_appear_in_recent_history(anna):
    """Watch readings are health data, not completed tasks or habit check-offs."""
    before = panel.history_sections(anna, panel._tz("Anna"), NOW.date())
    store.ingest("Anna", [
        {"type": "steps", "value": 1, "start": "2026-12-25T08:00:00-06:00", "end": "2026-12-25T09:00:00-06:00", "source": "W"},
        {"type": "steps", "value": 0, "start": "2026-12-25T09:00:00-06:00", "end": "2026-12-25T10:00:00-06:00", "source": "W"},
        R(),
    ])
    after = panel.history_sections(anna, panel._tz("Anna"), NOW.date())
    assert after == before
    assert not any("step" in h["text"].lower() or "heart" in h["text"].lower() for h in panel.build(anna, NOW).get("history", []))


def test_mcp_tool_is_read_only_summary(anna, ben, monkeypatch):
    monkeypatch.setattr(store, "_now", lambda: NOW)  # R() is dated 2026-12-25; "last 3 days" must not drift with the real clock
    store.ingest("Anna", [R()])
    out = agent_tools.execute("get_health_summary", {"days": 3}, anna)
    assert out["has_data"] is True and out["heart_rate_latest"]["value"] == 72
    assert "error" in agent_tools.execute("get_health_summary", {"member": "Anna"}, ben)
    assert agent_tools.execute("something_else", {}, anna) is None
    assert [t["name"] for t in agent_tools.TOOL_SCHEMAS] == ["get_health_summary"]


def test_manifest_loads():
    from module_packages.health.manifest import MODULE

    assert MODULE.id == "health" and MODULE.read_only_agent_tools == MODULE.owned_agent_tools == ["get_health_summary"]


def test_admin_reads_another_members_numbers_only_when_shared(anna, ben):
    from module_packages.daily.backend import member_health

    store.ingest("Ben", [{"type": "sleep", "value": 0, "unit": "min", "stage": "asleep", "start": "2026-12-25T01:00:00-06:00",
                          "end": "2026-12-25T07:00:00-06:00", "source": "Apple Watch"}])
    c = _app(anna)
    assert c.get("/api/v1/health/summary?member=Ben").status_code == 403
    assert "error" in agent_tools.execute("get_health_summary", {"member": "Ben"}, anna)
    member_health.set_share(ben, True)
    assert c.get("/api/v1/health/summary?member=Ben").status_code == 200
    assert "error" not in agent_tools.execute("get_health_summary", {"member": "Ben"}, anna)
