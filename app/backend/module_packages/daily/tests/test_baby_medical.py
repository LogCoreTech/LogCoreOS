"""Tests for the baby's medical history (loop round 3): labs, screens, the birth
record, things given at birth, body events, allergies, documents, the one
timeline (order, daily-log chip, hidden rows, the summary hook), the SSN wall,
the MCP tools and the routes."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby, baby_health, baby_medical, baby_profile, router
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service

NOW = datetime(2026, 12, 25, 22, 0, tzinfo=timezone.utc)  # 4:00 PM in Chicago
JPG = b"\xff\xd8\xff\xe0fakejpeg"
PDF = b"%PDF-1.4 fake"


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def guest(brain):
    g = auth_service.create_user("g@example.com", "password123", "Gus")
    g["feature_role"] = "guest"
    return g


# -- labs -----------------------------------------------------------------------------


def test_lab_glucose_from_the_birth_night(anna):
    r = baby_medical.log_lab(anna, "glucose", "88", at="2026-12-25T21:30", now=NOW)
    assert r["type"] == "lab" and r["test"] == "glucose" and r["unit"] == "mg/dL" and r["value_num"] == 88.0
    assert r["flagged"] is False and "ask_doctor" not in r
    assert r["at"] == "2026-12-26T03:30:00+00:00"  # 9:30 PM Chicago


def test_lab_quick_picks_and_other(anna):
    assert baby_medical.log_lab(anna, "Bilirubin", "6.1", now=NOW)["test"] == "bilirubin_serum"
    assert baby_medical.log_lab(anna, "blood type", "O+", now=NOW)["test"] == "blood_type"
    assert baby_medical.log_lab(anna, "coombs", "negative", now=NOW)["value_num"] is None
    o = baby_medical.log_lab(anna, "TSH", "4.2", unit="mIU/L", now=NOW)
    assert o["test"] == "other" and o["label"] == "TSH"
    assert set(baby_medical.LAB_TESTS) >= {"glucose", "bilirubin_serum", "bilirubin_skin", "blood_type", "coombs",
                                           "cbc", "hematocrit", "crp", "blood_culture", "other"}
    with pytest.raises(ValueError):
        baby_medical.log_lab(anna, "", "1", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_lab(anna, "glucose", "", now=NOW)


def test_lab_flag_only_from_the_range_the_lab_printed(anna):
    low = baby_medical.log_lab(anna, "glucose", "38", range="45-99", now=NOW)
    assert low["flagged"] is True and "Ask her doctor" in low["ask_doctor"]
    ok = baby_medical.log_lab(anna, "glucose", "60", range="45-99", now=NOW)
    assert ok["flagged"] is False
    assert baby_medical.log_lab(anna, "crp", "12", range="<5", now=NOW)["flagged"] is True
    # no range given: nothing is guessed, no generic range exists in the code
    none = baby_medical.log_lab(anna, "glucose", "20", now=NOW)
    assert none["flagged"] is False
    forced = baby_medical.log_lab(anna, "glucose", "20", flagged=True, now=NOW)
    assert forced["flagged"] is True


def test_lab_edit_recomputes_flag(anna):
    r = baby_medical.log_lab(anna, "glucose", "60", range="45-99", now=NOW)
    e = baby_health.edit_record(anna, r["id"], value="30")
    assert e["value_num"] == 30.0 and e["flagged"] is True
    e = baby_health.edit_record(anna, r["id"], flagged=False)
    assert e["flagged"] is True  # an explicit False never hides an out-of-range lab
    e = baby_health.edit_record(anna, r["id"], value="60", flagged=False)
    assert e["flagged"] is False


# -- screens ----------------------------------------------------------------------------


def test_screens(anna):
    h = baby_medical.log_screen(anna, "hearing", left="pass", right="refer", now=NOW)
    assert h["result"] == "refer" and h["flagged"] is True and "Ask her doctor" in h["ask_doctor"]
    assert baby_medical.log_screen(anna, "hearing", result="pass", now=NOW)["left"] == "pass"
    assert baby_medical.log_screen(anna, "cchd", result="pass", now=NOW)["flagged"] is False
    assert baby_medical.log_screen(anna, "cchd", result="repeat", now=NOW)["flagged"] is True
    assert baby_medical.log_screen(anna, "blood_spot", status="sent", now=NOW)["flagged"] is False
    assert baby_medical.log_screen(anna, "blood_spot", status="retest", now=NOW)["flagged"] is True
    assert baby_medical.log_screen(anna, "eye", result="pass", now=NOW)["label"] == "Eye check"
    assert baby_medical.log_screen(anna, "hip", result="refer", now=NOW)["flagged"] is True
    for bad in (("cchd", "maybe"), ("hip", "fail"), ("nose", "pass")):
        with pytest.raises(ValueError):
            baby_medical.log_screen(anna, bad[0], result=bad[1], now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_screen(anna, "hearing", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_screen(anna, "hearing", left="great", now=NOW)


# -- birth record -------------------------------------------------------------------------


def test_birth_prefill_then_upsert_and_profile_sync(anna):
    assert baby_medical.birth_state()["prefill"] is None  # nothing in code: the profile is the only source
    baby_profile.update(anna, {"birth_date": "2026-12-25", "birth_time": "6:32 PM", "birth_weight_oz": 102})
    st = baby_medical.birth_state("Anna")
    assert st["record"] is None and st["prefill"] == {"at": "2026-12-25T18:32", "weight_oz": 102.0, "weight_g": 2892}
    r = baby_medical.set_birth(anna, {"hospital": "Mercy", "apgar_1": 8, "apgar_5": 9, "gestational_weeks": 39,
                                      "delivery_type": "vaginal"}, now=NOW)
    assert r["at"] == "2026-12-26T00:32:00+00:00"  # 6:32 PM Chicago
    assert r["weight_oz"] == 102 and r["weight_g"] == 2892 and r["doctor"] is None  # prefilled, rest blank
    prof = baby_profile.get()
    assert prof["birth_date"] == "2026-12-25" and prof["birth_time"] == "6:32 PM"
    assert prof["birth_weight_oz"] == 102 and prof["apgar_5"] == 9 and prof["hospital"] == "Mercy"
    # second call = same record, only the fields given change
    r2 = baby_medical.set_birth(anna, {"doctor": "Dr. Lee", "length_cm": 50.8, "head_cm": 33}, now=NOW)
    assert r2["id"] == r["id"] and r2["doctor"] == "Dr. Lee" and r2["hospital"] == "Mercy"
    assert r2["length_in"] == 20.0 and baby_profile.get()["length_in"] == 20.0
    rows = [x for x in baby_health._load() if x["type"] == "birth"]
    assert len(rows) == 1
    assert baby_medical.birth_state()["prefill"] is None
    with pytest.raises(ValueError):
        baby_medical.set_birth(anna, {"apgar_1": 11}, now=NOW)
    with pytest.raises(ValueError):
        baby_medical.set_birth(anna, {"gestational_weeks": 5}, now=NOW)


def test_birth_weight_from_grams(anna):
    r = baby_medical.set_birth(anna, {"weight_g": 3000}, at="2026-12-25T18:32", now=NOW)
    assert r["weight_g"] == 3000 and r["weight_oz"] == pytest.approx(105.8, abs=0.1)


# -- given at birth, body events, allergies -------------------------------------------------


def test_procedures_and_hepb_links_to_the_vaccine_not_twice(anna):
    baby_profile.update(anna, {"birth_date": "2026-12-25"})
    v = baby_medical.log_procedure(anna, "vitamin_k", dose="1 mg", at="2026-12-25T19:00", now=NOW)
    assert v["label"] == "Vitamin K shot"
    h = baby_medical.log_procedure(anna, "hepb_birth", at="2026-12-25T19:10", now=NOW)
    assert h["vaccine_code"] == "hepb-1" and h["vaccine_record_id"]
    vac = [r for r in baby_health._load() if r["type"] == "vaccine"]
    assert len(vac) == 1 and vac[0]["code"] == "hepb-1" and vac[0]["done_on"] == "2026-12-25"
    sched = {i["code"]: i for i in baby_health.vaccine_schedule()["items"]}
    assert sched["hepb-1"]["status"] == "done"
    rows = baby_medical.timeline("Anna")["rows"]
    kinds = [r["kind"] for r in rows]
    assert kinds.count("vaccine") == 0 and kinds.count("procedure") == 2  # shown once
    # a later Hep B birth dose entry reuses the existing vaccine record
    h2 = baby_medical.log_procedure(anna, "hepb_birth", now=NOW)
    assert h2["vaccine_record_id"] == vac[0]["id"]
    assert len([r for r in baby_health._load() if r["type"] == "vaccine"]) == 1
    # other needs a label; phototherapy pair and NICU exist
    with pytest.raises(ValueError):
        baby_medical.log_procedure(anna, "other", now=NOW)
    for n in ("phototherapy_start", "phototherapy_stop", "nicu_in", "nicu_out", "oxygen", "eye_ointment"):
        assert baby_medical.log_procedure(anna, n, now=NOW)["name"] == n
    with pytest.raises(ValueError):
        baby_medical.log_procedure(anna, "bath", now=NOW)


def test_hepb_vaccine_already_marked_is_linked(anna):
    baby_profile.update(anna, {"birth_date": "2026-12-25"})
    m = baby_health.mark_vaccine(anna, "hepb-1", "2026-12-25", now=NOW)
    h = baby_medical.log_procedure(anna, "hepb_birth", now=NOW)
    assert h["vaccine_record_id"] == m["id"]
    assert len([r for r in baby_health._load() if r["type"] == "vaccine"]) == 1


def test_body_events_and_ssn_wall(anna):
    for k in ("first_pee", "first_meconium", "cord_fell_off", "discharge", "birth_cert_filed", "ssn_filed"):
        assert baby_medical.log_body_event(anna, k, now=NOW)["event"] == k
    ok = baby_medical.log_body_event(anna, "ssn_filed", note="Requested at the hospital, card comes by mail", now=NOW)
    assert ok["label"].startswith("Social Security card requested")
    for bad in ("123-45-6789", "123 45 6789", "123456789", "ssn is 078051120"):
        with pytest.raises(ValueError, match="Social Security"):
            baby_medical.log_body_event(anna, "ssn_filed", note=bad, now=NOW)
    with pytest.raises(ValueError, match="Social Security"):
        baby_medical.log_body_event(anna, "other", label="987-65-4321", now=NOW)
    with pytest.raises(ValueError, match="Social Security"):
        baby_medical.log_allergy(anna, "milk", note="123-45-6789", now=NOW)
    with pytest.raises(ValueError, match="Social Security"):
        baby_medical.log_lab(anna, "glucose", "88", note="id 123-45-6789", now=NOW)
    with pytest.raises(ValueError, match="Social Security"):
        baby_medical.set_birth(anna, {"note": "123-45-6789"}, now=NOW)
    # editing can't sneak one in either
    with pytest.raises(ValueError, match="Social Security"):
        baby_health.edit_record(anna, ok["id"], note="123-45-6789")
    # normal numbers are fine: phone-length digits, lab values, dates
    assert baby_medical.log_lab(anna, "glucose", "88", note="call 555-0100 or 2026-12-25", now=NOW)["value"] == "88"
    with pytest.raises(ValueError):
        baby_medical.log_body_event(anna, "other", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_body_event(anna, "sneeze", now=NOW)


def test_allergy(anna):
    a = baby_medical.log_allergy(anna, "Soap", "red rash", "mild", at="2026-12-25T20:00", now=NOW)
    assert a["severity"] == "mild" and a["what"] == "Soap"
    assert baby_medical.log_allergy(anna, "Milk", now=NOW)["severity"] == "unknown"
    with pytest.raises(ValueError):
        baby_medical.log_allergy(anna, "", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.log_allergy(anna, "x", severity="deadly", now=NOW)


# -- documents ---------------------------------------------------------------------------------


def test_document_stays_on_the_box_and_attaches(anna):
    lab = baby_medical.log_lab(anna, "glucose", "88", now=NOW)
    d = baby_medical.add_document(anna, PDF, "application/pdf", "Lab printout", "lab_printout", attach_to=lab["id"], now=NOW)
    path, mime = baby_medical.document_file(d["id"])
    assert path.read_bytes() == PDF and mime == "application/pdf" and "Baby" in str(path) and "documents" in str(path)
    alone = baby_medical.add_document(anna, JPG, "image/jpeg", "Discharge summary", "discharge_summary", now=NOW)
    rows = baby_medical.timeline("Anna")["rows"]
    by_id = {r["id"]: r for r in rows}
    assert d["id"] not in by_id and alone["id"] in by_id  # attached = a paperclip, standalone = a row
    assert by_id[lab["id"]]["attachments"][0]["id"] == d["id"]
    for args in ((b"x", "application/pdf"), (b"<?php", "image/png"), (PDF, "text/html"), (JPG, "application/pdf")):
        with pytest.raises(ValueError):
            baby_medical.add_document(anna, *args, now=NOW)
    with pytest.raises(ValueError):
        baby_medical.add_document(anna, PDF, "application/pdf", attach_to="nope", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.add_document(anna, PDF, "application/pdf", kind="resume", now=NOW)
    baby_health.set_hidden(anna, alone["id"])
    assert baby_medical.document_file(alone["id"]) == (None, None)  # hidden: kept, not served


# -- the timeline --------------------------------------------------------------------------------


def _seed(anna):
    baby_profile.update(anna, {"birth_date": "2026-12-25", "sex": "girl"})
    baby_medical.set_birth(anna, {"hospital": "Mercy"}, now=NOW)
    baby_medical.log_procedure(anna, "vitamin_k", at="2026-12-25T19:00", now=NOW)
    baby_medical.log_lab(anna, "glucose", "88", at="2026-12-25T21:30", now=NOW)
    baby_medical.log_body_event(anna, "first_pee", at="2026-12-25T20:10", now=NOW)
    baby_medical.log_screen(anna, "hearing", left="pass", right="pass", at="2026-12-26T09:00", now=NOW)
    baby_health.log_temp(anna, 99.1, at="2026-12-26T06:00", now=NOW)
    baby_health.log_weight(anna, lb=6, oz=4, on="2026-12-26", now=NOW)
    baby.add_entry(anna, "feed", at="2026-12-25T22:00", side="L", minutes=10, now=NOW)
    baby.add_entry(anna, "diaper", at="2026-12-25T23:00", diaper="wet", now=NOW)


def test_timeline_order_newest_first_from_birth(anna):
    _seed(anna)
    rows = baby_medical.timeline("Anna")["rows"]
    ts = [r["ts"] for r in rows]
    assert ts == sorted(ts, reverse=True)
    assert rows[-1]["kind"] == "birth" and rows[-1]["title"] == "Born"
    assert {"birth", "procedure", "lab", "body_event", "screen", "temp", "measure"} <= {r["kind"] for r in rows}
    glu = next(r for r in rows if r["kind"] == "lab")
    assert glu["title"] == "Glucose" and glu["value"] == "88 mg/dL" and glu["by"] == "Anna" and glu["editable"]


def test_timeline_leaves_out_feeds_diapers_sleep_until_the_chip(anna):
    _seed(anna)
    plain = baby_medical.timeline("Anna")
    assert plain["daily_included"] is False and not {"feed", "diaper", "sleep"} & {r["kind"] for r in plain["rows"]}
    both = baby_medical.timeline("Anna", daily=True)
    assert both["daily_included"] is True and {"feed", "diaper"} <= {r["kind"] for r in both["rows"]}
    assert both["total"] == plain["total"] + 2
    only = baby_medical.timeline("Anna", kinds=["feed"])
    assert {r["kind"] for r in only["rows"]} == {"feed"}
    labs = baby_medical.timeline("Anna", kinds=["lab", "screen"])
    assert {r["kind"] for r in labs["rows"]} == {"lab", "screen"}
    with pytest.raises(ValueError):
        baby_medical.timeline("Anna", kinds=["nonsense"])


def test_timeline_hide_not_delete_and_edit(anna):
    _seed(anna)
    row = next(r for r in baby_medical.timeline("Anna")["rows"] if r["kind"] == "lab")
    baby_health.set_hidden(anna, row["id"])
    assert row["id"] not in {r["id"] for r in baby_medical.timeline("Anna")["rows"]}
    hidden = {r["id"]: r for r in baby_medical.timeline("Anna", include_hidden=True)["rows"]}
    assert hidden[row["id"]]["hidden"] is True
    baby_health.set_hidden(anna, row["id"], False)
    assert row["id"] in {r["id"] for r in baby_medical.timeline("Anna")["rows"]}
    baby_health.edit_record(anna, row["id"], note="redrawn")
    assert "redrawn" in next(r for r in baby_medical.timeline("Anna")["rows"] if r["id"] == row["id"])["detail"]
    # a feed row hides through the log, and is not editable here
    feed = next(r for r in baby_medical.timeline("Anna", daily=True)["rows"] if r["kind"] == "feed")
    assert feed["source"] == "log" and feed["editable"] is False


def test_timeline_keeps_the_fever_rule(anna):
    baby_profile.update(anna, {"birth_date": "2026-12-25"})
    baby_health.log_temp(anna, 100.8, at="2026-12-26T06:00", now=NOW)
    row = baby_medical.timeline("Anna")["rows"][0]
    assert row["flag"] is True and "call the doctor now" in row["ask_doctor"]
    assert baby_health.log_temp(anna, 100.8, now=NOW)["call_doctor_now"] is True


def test_timeline_before_and_limit(anna):
    _seed(anna)
    tl = baby_medical.timeline("Anna", limit=2)
    assert len(tl["rows"]) == 2 and tl["total"] > 2
    older = baby_medical.timeline("Anna", before=tl["rows"][-1]["ts"])
    assert all(r["ts"] < tl["rows"][-1]["ts"] for r in older["rows"])


def test_timeline_daily_summary_hook_is_empty_and_ready(anna, monkeypatch):
    assert baby_medical.SUMMARY_SOURCES == []
    assert "daily_summary" not in baby_medical.timeline("Anna")["kinds"]
    src = lambda: [{"id": "ds-2026-12-26", "kind": "daily_summary", "source": "summary", "ts": "2026-12-27T05:59:00+00:00",
                    "title": "Daily summary", "value": "HR 120-150", "detail": "", "flag": False, "by": "", "hidden": False,
                    "editable": False}, {"kind": "something_else", "ts": "x"}]
    monkeypatch.setattr(baby_medical, "SUMMARY_SOURCES", [src])
    rows = baby_medical.timeline("Anna")["rows"]
    assert rows[0]["kind"] == "daily_summary" and len([r for r in rows if r["kind"] == "something_else"]) == 0
    assert "daily_summary" in baby_medical.timeline("Anna")["kinds"]
    assert [r["kind"] for r in baby_medical.timeline("Anna", kinds=["lab"])["rows"]] == []


def test_export_is_oldest_first_and_has_the_birth_record(anna):
    _seed(anna)
    ex = baby_medical.export_rows("Anna")
    ts = [r["ts"] for r in ex["rows"]]
    assert ts == sorted(ts) and ex["birth"]["hospital"] == "Mercy" and "not medical advice" in ex["profile_note"]


# -- tools and routes -----------------------------------------------------------------------------


def test_tools_registered_and_run(anna):
    names = {t["name"] for t in TOOL_SCHEMAS}
    new = ["log_baby_lab", "log_baby_screen", "set_baby_birth_record", "get_baby_birth_record", "log_baby_procedure",
           "log_baby_body_event", "log_baby_allergy", "get_baby_timeline"]
    assert set(new) <= names and set(new) <= set(MODULE.owned_agent_tools)
    for r in ("get_baby_timeline", "get_baby_birth_record"):
        assert r in READ_TOOLS and r in MODULE.read_only_agent_tools
    for w in new[:2] + new[2:3] + new[4:7]:
        assert w not in READ_TOOLS and w not in MODULE.read_only_agent_tools
    # every logging tool takes an optional past time
    for t in TOOL_SCHEMAS:
        if t["name"] in ("log_baby_lab", "log_baby_screen", "set_baby_birth_record", "log_baby_procedure",
                         "log_baby_body_event", "log_baby_allergy"):
            assert "at" in t["input_schema"]["properties"], t["name"]
    assert len(MODULE.owned_agent_tools) == len(set(MODULE.owned_agent_tools))
    lab = execute("log_baby_lab", {"test": "glucose", "value": "88", "unit": "mg/dL", "at": "2026-12-25T21:30"}, anna)
    assert lab["test"] == "glucose"
    assert execute("log_baby_lab", {"test": "glucose"}, anna)["error"]
    assert execute("log_baby_screen", {"kind": "hearing", "left": "pass", "right": "pass"}, anna)["result"] == "pass"
    assert execute("get_baby_birth_record", {}, anna)["prefill"] is None
    baby_profile.update(anna, {"birth_date": "2026-12-25", "birth_time": "6:32 PM", "birth_weight_oz": 102})
    assert execute("get_baby_birth_record", {}, anna)["prefill"]["weight_g"] == 2892
    b = execute("set_baby_birth_record", {"hospital": "Mercy"}, anna)
    assert b["type"] == "birth" and b["at"] == "2026-12-26T00:32:00+00:00"
    assert execute("log_baby_procedure", {"name": "hepb_birth", "at": "2026-12-25T19:10"}, anna)["vaccine_code"] == "hepb-1"
    assert execute("log_baby_body_event", {"kind": "first_pee"}, anna)["event"] == "first_pee"
    assert "error" in execute("log_baby_body_event", {"kind": "ssn_filed", "note": "123-45-6789"}, anna)
    assert execute("log_baby_allergy", {"what": "soap"}, anna)["what"] == "soap"
    tl = execute("get_baby_timeline", {"limit": 3}, anna)
    assert len(tl["rows"]) == 3 and "error" in execute("get_baby_timeline", {"kinds": ["zzz"]}, anna)
    assert len(execute("get_baby_health_log", {"type": "lab"}, anna)["records"]) == 1


def test_routes_exist_and_guests_cannot_read_or_write(anna, guest):
    paths = {r.path: r for r in router.router.routes}
    for p in ("/baby/timeline", "/baby/export", "/baby/birth", "/baby/documents/{record_id}"):
        deps = [d.call for d in paths[p].dependant.dependencies]
        assert router._not_guest in deps, p
    for kind in ("lab", "screen", "procedure", "body-event", "allergy"):
        assert kind in router._LOGGERS
    with pytest.raises(ValueError):
        baby_medical.log_lab(guest, "glucose", "88", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.set_birth(guest, {"hospital": "x"}, now=NOW)
    with pytest.raises(ValueError):
        baby_medical.add_document(guest, PDF, "application/pdf", now=NOW)
    out = router.baby_timeline(user=anna)
    assert "rows" in out
    r = router.baby_health_add("lab", {"test": "glucose", "value": "88", "at": "2026-12-25T21:30"}, user=anna)
    assert r["test"] == "glucose"
    with pytest.raises(Exception):
        router.baby_health_add("lab", {"test": "glucose", "value": "88", "now": "x"}, user=anna)
    put = router.baby_birth_put({"hospital": "Mercy", "at": "2026-12-25T18:32"}, user=anna)
    assert put["hospital"] == "Mercy"
    with pytest.raises(Exception):
        router.baby_birth_put({"bogus": 1}, user=anna)
    assert router.baby_export(user=anna)["birth"]["hospital"] == "Mercy"


def test_demo_seed_makes_a_mixed_timeline(anna):
    sys.path.insert(0, str(Path(__file__).parent))
    from baby_demo_seed import seed

    seed(anna)
    tl = baby_medical.timeline("Anna")
    kinds = {r["kind"] for r in tl["rows"]}
    assert {"birth", "lab", "screen", "procedure", "body_event", "allergy", "temp", "measure"} <= kinds
    assert tl["total"] >= 14 and any(r["flag"] for r in tl["rows"])
    assert baby_medical.timeline("Anna", daily=True)["total"] == tl["total"] + 2
    assert sum(1 for r in tl["rows"] if r["kind"] == "vaccine") == 0  # Hep B shown once, as given-at-birth


# -- review fixes (round 3, session 838) ------------------------------------------------


def _edit(anna, rid, **kw):
    return baby_health.edit_record(anna, rid, **kw)


def test_lab_edit_note_or_time_keeps_flag_and_value(anna):
    r = baby_medical.log_lab(anna, "blood type", "A positive", where="Mercy", now=NOW)
    assert r["value"] == "A+"  # the picker set: "A positive" is stored as A+
    t = baby_medical.timeline("Anna")["rows"][0]
    assert t["edit_value"] == "A+"  # the sheet prefills the whole value
    e = _edit(anna, r["id"], note="checked", at="2026-12-25T20:00")
    assert e["value"] == "A+" and e["note"] == "checked"
    g = baby_medical.log_lab(anna, "glucose", "30", range="45-99", now=NOW)
    assert g["flagged"] is True
    e = _edit(anna, g["id"], note="retest soon")
    assert e["flagged"] is True and e["value_num"] == 30.0  # not recomputed by a note edit
    e = _edit(anna, g["id"], value="60")
    assert e["flagged"] is False and e["value_num"] == 60.0
    with pytest.raises(ValueError):
        _edit(anna, g["id"], value="  ")


def test_lab_auto_flag_wins_over_explicit_false(anna):
    assert baby_medical.log_lab(anna, "glucose", "30", range="45-99", flagged=False, now=NOW)["flagged"] is True
    assert baby_medical.log_lab(anna, "glucose", "60", range="45-99", flagged=True, now=NOW)["flagged"] is True
    g = baby_medical.log_lab(anna, "glucose", "30", range="45-99", now=NOW)
    assert _edit(anna, g["id"], flagged=False)["flagged"] is True


def test_screen_edit_validates_and_recomputes_flag(anna):
    c = baby_medical.log_screen(anna, "cchd", "pass", now=NOW)
    assert _edit(anna, c["id"], result="repeat")["flagged"] is True
    assert _edit(anna, c["id"], result="pass")["flagged"] is False
    with pytest.raises(ValueError):
        _edit(anna, c["id"], result="maybe")
    h = baby_medical.log_screen(anna, "hearing", left="pass", right="pass", now=NOW)
    e = _edit(anna, h["id"], right="refer")
    assert e["result"] == "refer" and e["flagged"] is True and e["left"] == "pass"
    e = _edit(anna, h["id"], right="pass")
    assert e["result"] == "pass" and e["flagged"] is False
    with pytest.raises(ValueError):
        _edit(anna, h["id"], left="great")
    b = baby_medical.log_screen(anna, "blood_spot", status="sent", now=NOW)
    e = _edit(anna, b["id"], result="retest")
    assert e["status"] == "retest" and e["flagged"] is True
    with pytest.raises(ValueError):
        _edit(anna, c["id"], note="123-45-6789")


def test_allergy_and_document_edits_run_the_add_checks(anna):
    a = baby_medical.log_allergy(anna, "soap", severity="mild", now=NOW)
    with pytest.raises(ValueError):
        _edit(anna, a["id"], severity="awful")
    with pytest.raises(ValueError):
        _edit(anna, a["id"], what="   ")
    assert _edit(anna, a["id"], severity="Severe")["severity"] == "severe"
    d = baby_medical.add_document(anna, PDF, "application/pdf", title="Discharge", now=NOW)
    with pytest.raises(ValueError):
        _edit(anna, d["id"], title="  ")
    with pytest.raises(ValueError):
        _edit(anna, d["id"], doc_kind="selfie")
    assert _edit(anna, d["id"], doc_kind="Birth paper")["doc_kind"] == "birth_paper"


def test_no_family_constants_in_library_code():
    import inspect

    src = inspect.getsource(baby_medical)
    assert "2892" not in src and "18:32" not in src and not hasattr(baby_medical, "BIRTH_PREFILL")
    for t in TOOL_SCHEMAS:
        assert "2892" not in t["description"] and "18:32" not in t["description"]


def test_birth_without_profile_or_at_is_refused(anna):
    with pytest.raises(ValueError):
        baby_medical.set_birth(anna, {"hospital": "Mercy"}, now=NOW)


def test_vaccines_filter_keeps_hepb_birth_row_once_and_edit_moves_vaccine(anna):
    p = baby_medical.log_procedure(anna, "hepb_birth", at="2026-12-25T19:10", now=NOW)
    rows = baby_medical.timeline("Anna", kinds=["vaccine"])["rows"]
    assert [r["id"] for r in rows] == [p["id"]]
    assert len(baby_medical.timeline("Anna")["rows"]) == 1
    _edit(anna, p["id"], at="2026-12-24T23:30")  # 11:30 PM Chicago on the 24th
    v = next(r for r in baby_health._load() if r["id"] == p["vaccine_record_id"])
    assert v["done_on"] == "2026-12-24"


def test_document_attach_to_document_refused_and_failed_write_leaves_no_record(anna, monkeypatch):
    d = baby_medical.add_document(anna, PDF, "application/pdf", now=NOW)
    with pytest.raises(ValueError):
        baby_medical.add_document(anna, PDF, "application/pdf", attach_to=d["id"], now=NOW)
    before = len([r for r in baby_health._load() if r["type"] == "document"])
    monkeypatch.setattr(baby_medical, "doc_dir", lambda: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        baby_medical.add_document(anna, PDF, "application/pdf", now=NOW)
    assert len([r for r in baby_health._load() if r["type"] == "document"]) == before


def test_timeline_before_compares_as_time_and_mcp_limit_is_clamped(anna):
    baby_medical.log_lab(anna, "glucose", "88", at="2026-12-25T21:30", now=NOW)
    baby_medical.log_lab(anna, "glucose", "90", at="2026-12-25T22:30", now=NOW)
    # same moment written with a different offset: text order would get this wrong
    assert len(baby_medical.timeline("Anna", before="2026-12-25T23:00-06:00")["rows"]) == 2  # = 05:00Z
    assert len(baby_medical.timeline("Anna", before="2026-12-25T22:00-06:00")["rows"]) == 1  # = 04:00Z
    assert len(baby_medical.timeline("Anna", before="2026-12-25T21:00-06:00")["rows"]) == 0  # = 03:00Z
    assert len(execute("get_baby_timeline", {"limit": 0}, anna)["rows"]) == 2
    props = next(t for t in TOOL_SCHEMAS if t["name"] == "get_baby_timeline")["input_schema"]["properties"]["limit"]
    assert props["minimum"] == 1 and props["maximum"] == 200


def test_blank_delivery_type_never_erases_the_old_value(anna):
    baby_medical.set_birth(anna, {"hospital": "Mercy", "delivery_type": "vaginal", "weight_oz": 102}, at="2026-12-25T18:32", now=NOW)
    r = baby_medical.set_birth(anna, {"delivery_type": "", "hospital": "Mercy"}, now=NOW)
    assert r["delivery_type"] == "Vaginal"
    assert baby_profile.get()["delivery_type"] == "Vaginal"
