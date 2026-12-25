"""Tests for baby slice 2: health log, WHO growth percentiles, appointments,
the CDC vaccine schedule, milestones and photos, the MCP tools and the guest wall."""

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import baby_growth, baby_health, baby_profile, baby_vaccines
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service

JPG = b"\xff\xd8\xff\xe0fakejpeg"
NOW = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)  # 9:00 AM in Chicago


@pytest.fixture()
def users(brain):
    anna = auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")
    ben = auth_service.create_user("ben@example.com", "password123", "Ben", timezone="America/Chicago")
    return anna, ben


@pytest.fixture()
def born(users):
    anna, _ = users
    baby_profile.update(anna, {"name": "Rae", "birth_date": "2026-12-25", "sex": "girl",
                               "birth_weight_oz": 118, "length_in": 20, "head_circumference_in": 13.5})
    return anna


def test_who_data_is_bundled_and_percentiles_are_right():
    assert baby_growth.DATA.exists()
    # The median at birth is the 50th percentile (WHO boys: 3.3464 kg, girls length 49.1477 cm).
    assert baby_growth.percentile("weight_kg", "boys", 0, 3.3464) == pytest.approx(50, abs=0.2)
    assert baby_growth.percentile("length_cm", "girls", 0, 49.1477) == pytest.approx(50, abs=0.2)
    # The -2 SD line is about the 2.3rd percentile; +2 SD about the 97.7th.
    assert baby_growth.percentile("weight_kg", "boys", 0, 2.459) == pytest.approx(2.3, abs=0.2)
    assert baby_growth.percentile("weight_kg", "boys", 0, 4.419) == pytest.approx(97.7, abs=0.2)
    # inverse: the 50th line is the median; lines rise with age
    assert baby_growth.value_at("weight_kg", "boys", 0, 50) == pytest.approx(3.3464, abs=0.01)
    assert baby_growth.value_at("head_cm", "girls", 365, 50) > baby_growth.value_at("head_cm", "girls", 30, 50)
    assert baby_growth.sex_key("Girl") == "girls" and baby_growth.sex_key("x") is None
    assert "below" in baby_growth.band(1) and "between" in baby_growth.band(50)


def test_temperature_rule_under_3_months(born):
    anna = born
    hot = baby_health.log_temp(anna, 100.6, "F", now=NOW)
    assert hot["call_doctor_now"] is True and "100.4 F (38 C)" in hot["fact"] and "American Academy of Pediatrics" in hot["fact"]
    assert baby_health.log_temp(anna, 38, "C", now=NOW)["call_doctor_now"] is True  # 38 C = 100.4 F
    ok = baby_health.log_temp(anna, 99.1, now=NOW)
    assert ok["call_doctor_now"] is False and ok["under_3_months"] is True
    with pytest.raises(ValueError):
        baby_health.log_temp(anna, 400, "F", now=NOW)
    with pytest.raises(ValueError):
        baby_health.log_temp(anna, 99, "K", now=NOW)


def test_temperature_over_3_months_and_unknown_birth(users):
    anna, _ = users
    r = baby_health.log_temp(anna, 101, now=NOW)  # no birth date yet
    assert r["call_doctor_now"] is True and r["under_3_months"] is None and "birth date" in r["fact"]
    baby_profile.update(anna, {"birth_date": "2026-06-01"})
    old = baby_health.log_temp(anna, 101, now=NOW)
    assert old["under_3_months"] is False and old["call_doctor_now"] is False and "fact" not in old


def test_medicine_next_due_and_vitamin_d(born):
    anna = born
    v = baby_health.log_vitamin_d(anna, "1 mL", at="2026-12-25T08:00", now=NOW)
    due = datetime.fromisoformat(v["next_due"]) - datetime.fromisoformat(v["at"])
    assert due == timedelta(hours=24)
    m = baby_health.log_medicine(anna, "Gas drops", "0.3 mL", interval_hours=6, now=NOW)
    assert m["next_due"] is not None
    ov = baby_health.overview(NOW)
    assert {d["name"] for d in ov["medicine_due"]} == {"Vitamin D drops", "Gas drops"}
    with pytest.raises(ValueError):
        baby_health.log_medicine(anna, "", now=NOW)


def test_jaundice_symptom_and_validation(born):
    anna = born
    assert baby_health.log_jaundice(anna, "yellow on the face", bilirubin=8.2, now=NOW)["bilirubin"] == 8.2
    with pytest.raises(ValueError):
        baby_health.log_jaundice(anna, "", now=NOW)
    assert baby_health.log_symptom(anna, "congested", "mostly at night", now=NOW)["symptom"] == "congested"
    with pytest.raises(ValueError):
        baby_health.log_symptom(anna, "  ", now=NOW)


def test_growth_percentiles_use_birth_date_and_sex(born):
    anna = born
    r = baby_health.log_weight(anna, lb=8, oz=2, on="2026-12-25", now=NOW)
    assert r["weight_oz"] == 130 and 0 < r["weight_kg_pct"] < 100
    baby_health.log_measure(anna, length_in=21, head_in=14, on="2026-12-25", now=NOW)
    g = baby_health.growth()
    assert g["sex"] == "girls" and g["need"] == []
    assert g["points"][0]["id"] == "birth" and "weight_kg_pct" in g["points"][0]
    assert set(g["curves"]) == {"weight_kg", "length_cm", "head_cm"} and set(g["curves"]["weight_kg"]) == {"3", "15", "50", "85", "97"}
    assert g["latest"]["length_cm"]["percentile"] is not None and "where" in g["latest"]["length_cm"]
    with pytest.raises(ValueError):
        baby_health.log_measure(anna, now=NOW)
    with pytest.raises(ValueError):
        baby_health.log_measure(anna, weight_oz=5000, now=NOW)


def test_growth_without_sex_asks_for_it(users):
    anna, _ = users
    baby_profile.update(anna, {"birth_date": "2026-12-25"})
    baby_health.log_weight(anna, weight_oz=120, now=NOW)
    g = baby_health.growth()
    assert g["need"] == ["sex"] and g["curves"] == {} and "weight_kg_pct" not in g["points"][0]
    with pytest.raises(ValueError):
        baby_profile.update(anna, {"sex": "robot"})


def test_appointments_questions_and_said(born):
    anna = born
    a = baby_health.add_appointment(anna, "2027-01-02T10:00", "2-week checkup", "Dr. Lee",
                                    ["Feeding amounts?", "Vitamin D?"], now=NOW)
    assert a["done"] is False and a["questions"] == ["Feeding amounts?", "Vitamin D?"]
    e = baby_health.edit_record(anna, a["id"], said="Gaining well; come back in 2 months.")
    assert e["done"] is True and e["said"].startswith("Gaining")
    with pytest.raises(ValueError):
        baby_health.add_appointment(anna, "", now=NOW)


def test_vaccine_schedule_due_dates_and_done(born):
    anna = born
    s = baby_health.vaccine_schedule(date(2027, 3, 1))
    by = {i["code"]: i for i in s["items"]}
    assert by["dtap-1"]["due"] == "2027-02-25" and by["dtap-1"]["status"] == "due"
    assert by["hepb-1"]["status"] == "overdue" and by["mmr-1"]["due"] == "2027-12-25" and by["mmr-1"]["status"] == "upcoming"
    assert "cdc.gov" in s["source"]
    baby_health.mark_vaccine(anna, "hepb-1", "2026-12-25", now=NOW)
    again = {i["code"]: i for i in baby_health.vaccine_schedule(date(2027, 3, 1))["items"]}
    assert again["hepb-1"]["status"] == "done" and again["hepb-1"]["done_on"] == "2026-12-25"
    with pytest.raises(ValueError):
        baby_health.mark_vaccine(anna, "hepb-1", now=NOW)  # already done
    with pytest.raises(ValueError):
        baby_health.mark_vaccine(anna, "nope-9", now=NOW)
    # hiding the record un-marks it (nothing deleted), and it can be restored
    baby_health.set_hidden(anna, again["hepb-1"]["record_id"], True)
    assert {i["code"]: i for i in baby_health.vaccine_schedule(date(2027, 3, 1))["items"]}["hepb-1"]["status"] == "overdue"


def test_vaccine_dates_month_end():
    assert baby_vaccines.add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)
    assert all(a <= z for _, _, _, a, z in baby_vaccines.SCHEDULE)
    assert len(baby_vaccines.CODES) == len(baby_vaccines.SCHEDULE)


def test_milestone_and_photo_stay_on_the_box(born):
    anna = born
    m = baby_health.add_milestone(anna, "First smile", "2027-02-01", "At dad", now=NOW)
    ph = baby_health.add_photo(anna, m["id"], JPG, "image/jpeg", on="2027-02-01")
    assert ph["file"].endswith(".jpg") and ph["index"] == 0
    path, mime = baby_health.photo_file(m["id"], 0)
    assert path.read_bytes() == JPG and mime == "image/jpeg"
    assert "Baby" in str(path) and "photos" in str(path)
    assert baby_health.overview(NOW)["milestones"][0]["photos"][0]["on"] == "2027-02-01"
    with pytest.raises(ValueError):
        baby_health.add_photo(anna, m["id"], b"x", "application/pdf")
    with pytest.raises(ValueError):
        baby_health.add_photo(anna, "nope", JPG, "image/png")
    with pytest.raises(ValueError):
        baby_health.add_photo(anna, m["id"], b"x", "image/png")
    with pytest.raises(ValueError):  # claims PNG, bytes are a script
        baby_health.add_photo(anna, m["id"], b"<?php echo 1;", "image/png")
    with pytest.raises(ValueError):
        baby_health.add_photo(anna, m["id"], b"\x89PNG\r\n\x1a\n" + b"x" * (11 * 1024 * 1024), "image/png")
    heic = baby_health.add_photo(anna, m["id"], b"\0\0\0\x18ftypheic" + b"0" * 8, "image/heic")
    assert heic["ext"] == "heic" and baby_health.photo_file(m["id"], heic["index"])[1] == "image/heic"
    baby_health.set_hidden(anna, m["id"], True)
    assert baby_health.photo_file(m["id"], 0) == (None, None)  # hidden milestone: photo not served
    baby_health.set_hidden(anna, m["id"], False)
    assert baby_health.photo_file(m["id"], 0)[0] is not None
    assert baby_health.photo_file(m["id"], 5) == (None, None)
    with pytest.raises(ValueError):
        baby_health.add_milestone(anna, " ", now=NOW)


def test_hide_restore_edit_never_deletes(born):
    anna = born
    s = baby_health.log_symptom(anna, "fussy", now=NOW)
    baby_health.set_hidden(anna, s["id"], True)
    assert baby_health.list_records("symptom")["total"] == 0
    assert baby_health.list_records("symptom", include_hidden=True)["total"] == 1
    baby_health.set_hidden(anna, s["id"], False)
    assert baby_health.edit_record(anna, s["id"], note="after feeds")["note"] == "after feeds"
    assert baby_health.edit_record(anna, s["id"], bogus="x")["symptom"] == "fussy"  # unknown fields ignored
    with pytest.raises(ValueError):
        baby_health.set_hidden(anna, "nope")
    with pytest.raises(ValueError):
        baby_health.list_records("poke")


def test_family_shares_and_guests_are_blocked(users):
    anna, ben = users
    baby_health.log_symptom(anna, "hiccups", now=NOW)
    assert baby_health.list_records("symptom")["records"][0]["by"] == "Anna"
    guest = auth_service.create_user("g@example.com", "password123", "Gus")
    guest["feature_role"] = "guest"
    for call in (lambda: baby_health.log_temp(guest, 99), lambda: baby_health.log_symptom(guest, "x"),
                 lambda: baby_health.add_milestone(guest, "x"), lambda: baby_health.mark_vaccine(guest, "hepb-1"),
                 lambda: baby_health.add_photo(guest, "x", b"x", "image/png")):
        with pytest.raises(ValueError):
            call()


def test_guest_gets_403_on_health_reads(users):
    from fastapi import HTTPException

    from module_packages.daily.backend import router

    guest = auth_service.create_user("g3@example.com", "password123", "Gus3")
    guest["feature_role"] = "guest"
    with pytest.raises(HTTPException) as e:
        router._not_guest(guest)
    assert e.value.status_code == 403
    paths = {r.path: r for r in router.router.routes}
    for p in ("/baby/health", "/baby/growth", "/baby/vaccines", "/baby/health/records"):
        deps = [d.call for d in paths[p].dependant.dependencies]
        assert router._not_guest in deps, p


def test_mcp_tools_exist_cover_every_function_and_run(born):
    anna = born
    names = {t["name"] for t in TOOL_SCHEMAS}
    new = ["log_temperature", "log_baby_weight", "log_baby_measurement", "log_jaundice", "log_medicine", "log_vitamin_d",
           "log_symptom", "get_baby_health", "get_baby_growth", "add_baby_appointment", "edit_baby_health_record",
           "get_baby_health_log", "hide_baby_health_record", "get_baby_vaccines", "mark_baby_vaccine_done", "add_baby_milestone"]
    assert set(new) <= names <= set(MODULE.owned_agent_tools) | names
    assert set(new) <= set(MODULE.owned_agent_tools)
    for r in ("get_baby_health", "get_baby_growth", "get_baby_health_log", "get_baby_vaccines"):
        assert r in READ_TOOLS and r in MODULE.read_only_agent_tools
    t = execute("log_temperature", {"value": 101.2, "unit": "F"}, anna)
    assert t["call_doctor_now"] is True
    assert execute("log_temperature", {"value": 5}, anna)["error"]
    execute("log_vitamin_d", {"dose": "1 mL"}, anna)
    execute("log_baby_weight", {"lb": 7, "oz": 12}, anna)
    appt = execute("add_baby_appointment", {"at": "2027-01-02T10:00", "questions": ["Sleep?"]}, anna)
    assert execute("edit_baby_health_record", {"id": appt["id"], "said": "all good"}, anna)["done"] is True
    execute("log_jaundice", {"note": "mild"}, anna)
    execute("log_symptom", {"symptom": "gassy"}, anna)
    execute("log_medicine", {"name": "Tylenol", "dose": "x"}, anna)
    execute("log_baby_measurement", {"length_in": 21}, anna)
    assert execute("mark_baby_vaccine_done", {"code": "hepb-1"}, anna)["code"] == "hepb-1"
    ms = execute("add_baby_milestone", {"title": "Rolled over"}, anna)
    assert ms["title"] == "Rolled over"
    assert execute("get_baby_vaccines", {}, anna)["items"]
    assert execute("get_baby_growth", {}, anna)["points"]
    assert len(execute("get_baby_health_log", {"type": "symptom"}, anna)["records"]) == 1
    assert execute("hide_baby_health_record", {"id": ms["id"]}, anna)["hidden"] is True
    ov = execute("get_baby_health", {}, anna)
    assert ov["medicine_due"] and ov["appointments"] and not ov["milestones"]
    assert "100.4 F" in ov["rule"]


def test_edit_empty_at_is_rejected_and_old_value_kept(born):
    anna = born
    s = baby_health.log_symptom(anna, "fussy", at="2026-12-25T08:00", now=NOW)
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, s["id"], at="")
    assert baby_health.list_records("symptom")["records"][0]["at"] == s["at"]
    baby_health.list_records()  # sorting still works


def test_router_bad_bodies_are_422_not_500(born):
    from fastapi import HTTPException

    from module_packages.daily.backend import router

    anna = born
    s = baby_health.log_symptom(anna, "fussy", now=NOW)
    bad_posts = [("symptom", {"symptom": "x", "now": "2020-01-01"}), ("symptom", {"symptom": "x", "bogus": 1}),
                 ("symptom", {"symptom": 5}), ("temp", {"value": {"a": 1}}), ("temp", {"value": "abc"})]
    for kind, body in bad_posts:
        with pytest.raises(HTTPException) as e:
            router.baby_health_add(kind, body, anna)
        assert e.value.status_code == 422, (kind, body)
    for body in ({"now": "x"}, {"bogus": 1}, {"at": ""}, {"note": {"a": 1}, "record_id": "z"}):
        with pytest.raises(HTTPException) as e:
            router.baby_health_edit(s["id"], body, anna)
        assert e.value.status_code == 422, body
    m = baby_health.log_measure(anna, weight_oz=100, now=NOW)
    with pytest.raises(HTTPException) as e:
        router.baby_health_edit(m["id"], {"weight_oz": [1]}, anna)
    assert e.value.status_code == 422
