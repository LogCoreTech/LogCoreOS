"""Tests for everyone's health history (loop round 4): the pickers that refuse bad values on add AND edit,
per-member storage, the baby's old records, privacy (API + MCP) and the 'share with spouse' switch."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest
from fastapi import HTTPException

from module_packages.daily.backend import baby, baby_health, baby_medical, baby_profile, member_health, router
from module_packages.daily.backend.agent_tools import READ_TOOLS, TOOL_SCHEMAS, execute
from module_packages.daily.manifest import MODULE
from services import auth_service, contacts_service

NOW = datetime(2026, 12, 25, 22, 0, tzinfo=timezone.utc)
PDF = b"%PDF-1.4 fake"


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


@pytest.fixture()
def jaylin(anna):
    return auth_service.create_user("jay@example.com", "password123", "Jaylin", role="admin", timezone="America/Chicago")


@pytest.fixture()
def guest(anna):
    g = auth_service.create_user("g@example.com", "password123", "Gus")
    g["feature_role"] = "guest"
    return g


# -- A. pickers: the same list as Contacts, refused when outside it, on add AND edit ------------------------


def test_blood_type_list_matches_contacts():
    assert set(baby_medical.BLOOD_TYPES) == set(contacts_service.BLOOD_TYPES)
    assert len(baby_medical.BLOOD_TYPES) == 9


@pytest.mark.parametrize("typed,canon", [("O+", "O+"), ("o pos", "O+"), ("AB negative", "AB-"), ("a-", "A-"),
                                         ("Not known yet", "Unknown"), ("unknown", "Unknown")])
def test_pick_blood_type_normalizes(typed, canon):
    assert baby_medical.pick(typed, baby_medical.BLOOD_TYPES, "blood type") == canon


def test_baby_blood_type_profile_refuses_free_text(anna):
    for bad in ("C+", "O", "positive", "banana"):
        with pytest.raises(ValueError):
            baby_profile.update(anna, {"blood_type": bad})
    assert baby_profile.update(anna, {"blood_type": "o pos"})["blood_type"] == "O+"


def test_lab_blood_type_and_coombs_are_pickers_add_and_edit(anna):
    ok = baby_medical.log_lab(anna, "blood type", "B pos", now=NOW)
    assert ok["value"] == "B+" and ok["value_num"] is None and ok["unit"] == ""
    for bad in ("Z+", "maybe", ""):
        with pytest.raises(ValueError):
            baby_medical.log_lab(anna, "blood_type", bad, now=NOW)
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, ok["id"], value="Q-")  # edit shares the add path's check
    assert baby_health.edit_record(anna, ok["id"], value="ab-")["value"] == "AB-"
    c = baby_medical.log_lab(anna, "coombs", "negative", now=NOW)
    assert c["value"] == "Negative"
    with pytest.raises(ValueError):
        baby_medical.log_lab(anna, "coombs", "weak positive", now=NOW)
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, c["id"], value="sort of")
    assert baby_health.edit_record(anna, c["id"], value="Pending")["value"] == "Pending"
    # the MCP tool refuses the same values and returns the error text
    assert execute("log_baby_lab", {"test": "blood type", "value": "nope"}, anna)["error"]
    assert execute("log_baby_lab", {"test": "coombs", "value": "Positive"}, anna)["value"] == "Positive"


def test_delivery_type_is_a_picker_everywhere(anna):
    assert "Vaginal (induced)" in baby_medical.DELIVERY_TYPES and len(baby_medical.DELIVERY_TYPES) == 6
    r = baby_medical.set_birth(anna, {"delivery_type": "c-section (unplanned)", "birth_date": None}, at="2026-12-25T18:32", now=NOW)
    assert r["delivery_type"] == "C-section (unplanned)"
    assert baby_profile.get()["delivery_type"] == "C-section (unplanned)"
    for bad in ("induction", "stork", "C-section"):
        with pytest.raises(ValueError):
            baby_medical.set_birth(anna, {"delivery_type": bad}, now=NOW)
        with pytest.raises(ValueError):
            baby_profile.update(anna, {"delivery_type": bad})
    assert baby_medical.set_birth(anna, {"delivery_type": ""}, now=NOW)["delivery_type"] == "C-section (unplanned)"  # blank never erases


def test_birth_weight_pounds_and_ounces_stay_lossless(anna):
    # the screen sends total ounces (6 lb 6 oz = 102); grams are kept beside it as before
    r = baby_medical.set_birth(anna, {"weight_oz": 6 * 16 + 6}, at="2026-12-25T18:32", now=NOW)
    assert r["weight_oz"] == 102 and r["weight_g"] == 2892


def test_temperature_method_is_a_picker_add_and_edit(anna):
    t = baby_health.log_temp(anna, 99.1, method="Armpit", now=NOW)
    assert t["method"] == "armpit"
    with pytest.raises(ValueError):
        baby_health.log_temp(anna, 99.1, method="telepathy", now=NOW)
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, t["id"], method="telepathy")
    assert baby_health.edit_record(anna, t["id"], method="rectal")["method"] == "rectal"
    assert baby_health.log_temp(anna, 99.1, now=NOW)["method"] == ""


def test_other_baby_screen_choices_still_refused(anna):
    for kind, bad in (("hearing", "maybe"), ("cchd", "pass-ish"), ("eye", "fail")):
        with pytest.raises(ValueError):
            baby_medical.log_screen(anna, kind, result=bad, left=bad if kind == "hearing" else "", now=NOW)
    s = baby_medical.log_screen(anna, "eye", result="pass", now=NOW)
    with pytest.raises(ValueError):
        baby_health.edit_record(anna, s["id"], result="fail")
    with pytest.raises(ValueError):
        baby_medical.log_allergy(anna, "milk", severity="awful", now=NOW)


# -- B. adult record types: pickers refuse on add and edit ------------------------------------------------------


def test_adult_records_and_every_picker_add_and_edit(anna):
    v = member_health.log_vitals(anna, None, 118, 76, 64, "home cuff", at="2026-12-20T08:00", now=NOW)
    assert v["sys"] == 118 and v["where"] == "home cuff" and v["at"] == "2026-12-20T14:00:00+00:00"
    for kwargs in ({"where": "gym"}, {"sys": 500, "dia": 80}, {"sys": 120}, {}):
        with pytest.raises(ValueError):
            member_health.log_vitals(anna, None, **({"dia": None, "pulse": None} | kwargs), now=NOW)
    with pytest.raises(ValueError):
        member_health.edit_record(anna, v["id"], None, where="gym")
    with pytest.raises(ValueError):
        member_health.edit_record(anna, v["id"], None, sys=900)
    assert member_health.edit_record(anna, v["id"], None, sys=122)["sys"] == 122

    c = member_health.log_condition(anna, None, "Gestational diabetes", "resolved", "2026-12-25", now=NOW)
    assert c["status"] == "resolved"
    with pytest.raises(ValueError):
        member_health.log_condition(anna, None, "x", "probable", now=NOW)
    with pytest.raises(ValueError):
        member_health.edit_record(anna, c["id"], None, status="probable")
    assert member_health.edit_record(anna, c["id"], None, status="active")["ended_on"] == ""

    for bad in ("rabies", ""):
        with pytest.raises(ValueError):
            member_health.log_vaccine(anna, None, bad, now=NOW)
    vac = member_health.log_vaccine(anna, None, "Tdap", at="2026-10-01", now=NOW)
    assert vac["vaccine"] == "tdap_td"
    with pytest.raises(ValueError):
        member_health.edit_record(anna, vac["id"], None, vaccine="rabies")

    fh = member_health.log_family_history(anna, None, "Mother", "high blood pressure", now=NOW)
    assert fh["relative"] == "mother"
    with pytest.raises(ValueError):
        member_health.log_family_history(anna, None, "stranger", "x", now=NOW)
    with pytest.raises(ValueError):
        member_health.edit_record(anna, fh["id"], None, relative="stranger")

    with pytest.raises(ValueError):
        member_health.log_allergy(anna, None, "penicillin", severity="awful", now=NOW)
    a = member_health.log_allergy(anna, None, "penicillin", "rash", "moderate", now=NOW)
    with pytest.raises(ValueError):
        member_health.edit_record(anna, a["id"], None, severity="awful")

    lab = member_health.log_lab(anna, None, "A1C", "5.4", range="4-5.6", now=NOW)
    assert lab["test"] == "a1c" and lab["unit"] == "%" and lab["flagged"] is False
    assert member_health.edit_record(anna, lab["id"], None, value="6.2")["flagged"] is True
    assert member_health.edit_record(anna, lab["id"], None, value="5.0", flagged=False)["flagged"] is False
    with pytest.raises(ValueError):
        member_health.log_lab(anna, None, "blood type", "O+", now=NOW)  # blood type is the profile's, not a lab row
    med = member_health.log_medicine(anna, None, "Iron", "65 mg", "low ferritin", now=NOW)
    assert med["why"] == "low ferritin"
    assert member_health.edit_record(anna, med["id"], None, stopped_on="2027-02-01")["stopped_on"] == "2027-02-01"
    with pytest.raises(ValueError):
        member_health.log_condition(anna, None, "SSN 123-45-6789", now=NOW)  # the Social Security wall


def test_postpartum_plain_numbers_and_no_diagnosis_fields(anna):
    p = member_health.log_postpartum(anna, None, "EPDS", score=8, wording="Below the clinic's follow-up line", now=NOW)
    assert p["kind"] == "mood_screen" and p["score"] == 8 and "diagnosis" not in p
    for args in ({"kind": "mood_screen", "score": 99}, {"kind": "mood_screen"}, {"kind": "made_up"}, {"kind": "bp_check", "sys": 120}):
        with pytest.raises(ValueError):
            member_health.log_postpartum(anna, None, now=NOW, **args)
    with pytest.raises(ValueError):
        member_health.edit_record(anna, p["id"], None, score=99)
    bp = member_health.log_postpartum(anna, None, "bp_check", sys=118, dia=76, now=NOW)
    assert (bp["sys"], bp["dia"]) == (118, 76)
    sixwk = member_health.log_postpartum(anna, None, "checkup_6wk", note="Stitches healed", at="2027-02-05T10:00", now=NOW)
    assert sixwk["label"] == "6-week checkup"
    tl = member_health.timeline(anna, "me")
    assert tl["warning"] == member_health.POSTPARTUM_WARNING == "If something feels wrong, call her doctor."
    titles = {r["title"] for r in tl["rows"]}
    assert {"Mood screening score", "Blood pressure check", "6-week checkup"} <= titles
    mood = next(r for r in tl["rows"] if r["title"] == "Mood screening score")
    assert mood["value"] == "score 8" and "clinic" in mood["detail"]


def test_postpartum_feeding_can_link_to_the_baby_feed(anna):
    e = baby.add_entry(anna, "feed", side="bottle", oz=2, milk="breastmilk", now=NOW)
    ok = member_health.log_postpartum(anna, None, "feeding", baby_entry_id=e["id"], now=NOW)
    assert ok["baby_entry_id"] == e["id"]
    with pytest.raises(ValueError):
        member_health.log_postpartum(anna, None, "feeding", baby_entry_id="nope", now=NOW)


# -- per-member storage and the baby's old records ----------------------------------------------------------------


def test_each_member_has_their_own_list_and_the_baby_store_is_untouched(anna, jaylin):
    baby_medical.log_lab(anna, "glucose", "88", at="2026-12-25T21:30", now=NOW)
    old = list(baby_health._load())
    member_health.log_vitals(anna, None, 120, 80, now=NOW)
    member_health.log_condition(jaylin, "me", "Anemia", now=NOW)
    assert baby_health._load() == old  # adult writes never touch the baby's store
    assert [r["type"] for r in member_health._load("Anna")] == ["vitals"]
    assert [r["type"] for r in member_health._load("Jaylin")] == ["condition"]
    assert member_health.resolve(anna, "jaylin") == "Jaylin" and member_health.resolve(anna, "BABY") == "baby"
    with pytest.raises(ValueError):
        member_health.resolve(anna, "Nobody")


def test_old_baby_records_read_through_the_member_timeline(anna, jaylin):
    baby_medical.log_lab(anna, "glucose", "88", at="2026-12-25T21:30", now=NOW)
    baby_health.log_symptom(anna, "hiccups", now=NOW)
    baby_medical.log_allergy(anna, "formula", now=NOW)
    before = list(baby_health._load())
    for who in (anna, jaylin):  # both parents read the baby's, with no share switch
        tl = member_health.timeline(who, "baby")
        assert {"lab", "symptom", "allergy"} <= {r["kind"] for r in tl["rows"]}
        assert tl["rows"] == baby_medical.timeline(who["name"])["rows"]
    assert baby_health._load() == before  # reading changed nothing
    # the old route's function still works the same
    assert baby_medical.timeline("Anna")["total"] == 3
    # both parents may add to her record; adult-only kinds are refused for her
    assert member_health.log_lab(jaylin, "baby", "glucose", "70", now=NOW)["test"] == "glucose"
    with pytest.raises(ValueError):
        member_health.log_vitals(anna, "baby", 100, 60, now=NOW)


# -- privacy: default private, the switch, API and MCP ----------------------------------------------------------


def test_private_by_default_and_the_other_parent_is_refused_everywhere(anna, jaylin):
    assert member_health.DEFAULT_SHARE_WITH_SPOUSE is False
    member_health.set_spouse_write(anna, False)  # her switch off = the old fully-private record
    mine = member_health.log_condition(anna, None, "Migraine", now=NOW)
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(jaylin, "Anna")
    with pytest.raises(member_health.AccessDenied):
        member_health.export_rows(jaylin, "Anna")
    with pytest.raises(member_health.AccessDenied):
        member_health.get_blood_type(jaylin, "Anna")
    with pytest.raises(member_health.AccessDenied):
        member_health.document_file(jaylin, "Anna", mine["id"])
    # API: 403, never the data
    with pytest.raises(HTTPException) as e:
        router.member_timeline("Anna", None, False, 500, None, jaylin)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        router.member_export("Anna", jaylin)
    assert e.value.status_code == 403
    # MCP: an error, never the data
    out = execute("get_member_timeline", {"member": "Anna"}, jaylin)
    assert "private" in out["error"] and "Migraine" not in str(out)
    assert execute("get_member_blood_type", {"member": "Anna"}, jaylin)["error"]
    # the owner (admin or not) sees their own; the admin role does not open someone else's
    assert [r["value"] for r in member_health.timeline(anna, "me")["rows"]] == ["Migraine"]
    assert [r["value"] for r in execute("get_member_timeline", {}, anna)["rows"]] == ["Migraine"]


def test_only_the_owner_edits_or_hides_a_grownups_record(anna, jaylin, guest):
    rec = member_health.log_condition(anna, None, "Migraine", now=NOW)
    assert "added_by" not in rec  # own login, own entry: no stamp
    member_health.set_spouse_write(anna, False)
    member_health.set_share(anna, True)
    for fn in (lambda: member_health.edit_record(jaylin, rec["id"], "Anna", note="x"),
               lambda: member_health.set_hidden(jaylin, rec["id"], "Anna"),
               lambda: member_health.log_condition(guest, "Anna", "x", now=NOW)):
        with pytest.raises(member_health.AccessDenied):
            fn()
    assert [r["value"] for r in member_health.timeline(anna, "me")["rows"]] == ["Migraine"]


def test_spouse_adds_with_added_by_stamp_and_switch_off_refuses(anna, jaylin):
    member_health.set_spouse_write(anna, False)
    with pytest.raises(member_health.AccessDenied):
        member_health.log_condition(jaylin, "Anna", "Asthma", now=NOW)
    member_health.set_spouse_write(anna, True)
    r = member_health.log_condition(jaylin, "Anna", "Asthma", now=NOW)
    assert r["by"] == "Jaylin" and r["added_by"] == "Added by Jaylin"
    row = member_health.timeline(anna, "me")["rows"][0]
    assert row["value"] == "Asthma" and row["added_by"] == "Added by Jaylin"
    # with the switch on he can read it too; turning it off closes everything again
    assert member_health.timeline(jaylin, "Anna")["total"] == 1
    member_health.set_spouse_write(anna, False)
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(jaylin, "Anna")
    with pytest.raises(member_health.AccessDenied):
        member_health.export_rows(jaylin, "Anna")
    assert execute("get_member_timeline", {"member": "Anna"}, jaylin)["error"]


def test_agent_key_adds_for_the_parent_with_via_altair_stamp(anna, jaylin):
    key_user = {**jaylin, "_api_key": {"id": 1, "name": "Altair"}}
    out = execute("log_member_health", {"member": "Anna", "kind": "condition", "name": "Eczema"}, key_user)
    assert out["added_by"] == "Added by Jaylin (via Altair)"
    own = execute("log_member_health", {"kind": "condition", "name": "Own"}, key_user)
    assert own["added_by"] == "Added by Jaylin (via Altair)"
    rows = {r["value"]: r for r in member_health.timeline(anna, "me")["rows"]}
    assert rows["Eczema"]["added_by"] == "Added by Jaylin (via Altair)"
    member_health.set_spouse_write(anna, False)
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(jaylin, "Anna")  # switch off: no read


def test_baby_parent_add_keeps_working_and_key_stamps(anna, jaylin):
    key_user = {**jaylin, "_api_key": {"id": 1}}
    rec = baby_health._add(key_user, "temp", {"f": 98.6, "c": 37.0}, NOW)
    assert rec["added_by"] == "Added by Jaylin (via Altair)"
    plain = baby_health._add(anna, "temp", {"f": 98.6, "c": 37.0}, NOW)
    assert "added_by" not in plain


def test_guest_and_unknown_member_refused_on_add(anna, jaylin, guest):
    with pytest.raises(member_health.AccessDenied):
        member_health.log_condition(guest, "Anna", "x", now=NOW)
    with pytest.raises(member_health.AccessDenied):
        member_health.log_condition(guest, "me", "x", now=NOW)
    with pytest.raises(ValueError):
        member_health.log_condition(anna, "Nobody", "x", now=NOW)


def test_share_switch_behaviour(anna, jaylin, guest):
    member_health.log_condition(anna, None, "Migraine", now=NOW)
    assert member_health.settings("Anna") == {"share_with_spouse": False, "spouse_write": True, "helper_health": False}
    member_health.set_spouse_write(anna, False)
    # only the owner flips their own switch
    with pytest.raises(member_health.AccessDenied):
        member_health.set_share(jaylin, True, "Anna")
    assert execute("set_health_sharing", {"share_with_spouse": True}, jaylin)["share_with_spouse"] is True  # hers
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(jaylin, "Anna")  # her own switch does not open his
    assert member_health.set_share(anna, True)["share_with_spouse"] is True
    assert [r["value"] for r in member_health.timeline(jaylin, "Anna")["rows"]] == ["Migraine"]
    assert [m["member"] for m in member_health.members_for(jaylin)] == ["Jaylin", "baby", "Anna", "Gus"]  # Gus: stored as a parent, only the fixture dict says guest
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(guest, "Anna")  # a guest never reads it, switch or not
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(guest, "baby")
    member_health.set_share(anna, False)  # back to private at once
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(jaylin, "Anna")
    assert [m["member"] for m in member_health.members_for(jaylin)] == ["Jaylin", "baby", "Gus"]
    with pytest.raises(member_health.AccessDenied):
        member_health.set_share(guest, True)


def test_the_default_is_one_config_value(anna, jaylin, monkeypatch):
    monkeypatch.setattr(member_health, "DEFAULT_SHARE_WITH_SPOUSE", True)  # the 'both see both' answer
    monkeypatch.setattr(member_health, "DEFAULT_SPOUSE_WRITE", False)
    member_health.log_condition(anna, None, "Migraine", now=NOW)
    assert member_health.timeline(jaylin, "Anna")["total"] == 1
    member_health.set_share(anna, False)  # her own explicit choice still wins over the default
    with pytest.raises(member_health.AccessDenied):
        member_health.timeline(jaylin, "Anna")


# -- blood type = the profile's field, one copy ----------------------------------------------------------------------


def test_blood_type_lives_on_the_profile_not_a_second_copy(anna):
    assert member_health.get_blood_type(anna)["blood_type"] == ""
    assert member_health.set_blood_type(anna, None, "o pos")["blood_type"] == "O+"
    assert member_health.get_blood_type(anna)["blood_type"] == "O+"
    assert contacts_service.get_self_contact("Anna")["blood_type"] == "O+"
    for bad in ("Z+", "positive", ""):
        with pytest.raises(ValueError):
            member_health.set_blood_type(anna, None, bad)
    assert member_health.timeline(anna, "me")["blood_type"] == "O+"
    assert not [r for r in member_health._load("Anna") if r["type"] == "blood_type"]
    assert execute("set_member_blood_type", {"blood_type": "Q+"}, anna)["error"]
    assert execute("set_member_blood_type", {"blood_type": "AB-"}, anna)["blood_type"] == "AB-"
    assert member_health.set_blood_type(anna, "baby", "B+")["blood_type"] == "B+"
    assert baby_profile.get()["blood_type"] == "B+"


# -- timeline, filters, documents, MCP --------------------------------------------------------------------------------


def test_timeline_order_filter_hidden_and_before(anna):
    member_health.log_vitals(anna, None, 120, 80, at="2026-12-01T09:00", now=NOW)
    member_health.log_lab(anna, None, "TSH", "2.1", range="0.4-4.0", at="2026-12-10T09:00", now=NOW)
    gone = member_health.log_surgery(anna, None, "Appendectomy", "Mercy", at="2019-05-01T09:00", now=NOW)
    tl = member_health.timeline(anna)
    assert [r["kind"] for r in tl["rows"]] == ["lab", "vitals", "surgery"]
    assert [r["kind"] for r in member_health.timeline(anna, None, ["vitals"])["rows"]] == ["vitals"]
    with pytest.raises(ValueError):
        member_health.timeline(anna, None, ["nonsense"])
    assert member_health.timeline(anna, None, before="2026-12-05T00:00")["total"] == 2
    member_health.set_hidden(anna, gone["id"], None)
    assert member_health.timeline(anna)["total"] == 2
    assert member_health.timeline(anna, include_hidden=True)["total"] == 3
    assert member_health.set_hidden(anna, gone["id"], None, False)["hidden"] is False
    ex = member_health.export_rows(anna)
    assert [r["kind"] for r in ex["rows"]] == ["surgery", "vitals", "lab"]  # oldest first for the doctor


def test_adult_document_stays_private_and_opens_for_the_owner(anna, jaylin):
    d = member_health.add_document(anna, None, PDF, "application/pdf", "Lab printout", "lab_printout", now=NOW)
    assert d["doc_kind"] == "lab_printout" and d["ext"] == "pdf"
    with pytest.raises(ValueError):
        member_health.add_document(anna, None, PDF, "application/pdf", "x", "selfie", now=NOW)
    with pytest.raises(ValueError):
        member_health.add_document(anna, None, b"not a pdf", "application/pdf", "x", now=NOW)
    path, mime = member_health.document_file(anna, None, d["id"])
    assert path is not None and mime == "application/pdf"
    member_health.set_spouse_write(anna, False)
    with pytest.raises(member_health.AccessDenied):
        member_health.document_file(jaylin, "Anna", d["id"])


def test_member_mcp_tools_are_declared_and_work_by_name_with_a_past_time(anna, jaylin):
    names = {t["name"] for t in TOOL_SCHEMAS}
    new = {"get_member_timeline", "log_member_health", "edit_member_health_record", "hide_member_health_record",
           "get_member_blood_type", "set_member_blood_type", "set_health_sharing"}
    assert new <= names and new <= set(MODULE.owned_agent_tools)
    assert {"get_member_timeline", "get_member_blood_type"} <= set(READ_TOOLS) & set(MODULE.read_only_agent_tools)
    assert not {"log_member_health", "set_member_blood_type"} & set(MODULE.read_only_agent_tools)
    schema = next(t for t in TOOL_SCHEMAS if t["name"] == "log_member_health")["input_schema"]["properties"]
    assert schema["relative"]["enum"] and schema["vaccine"]["enum"] and schema["postpartum_kind"]["enum"]
    dl = next(t for t in TOOL_SCHEMAS if t["name"] == "set_baby_birth_record")["input_schema"]["properties"]["delivery_type"]
    assert dl["enum"] == list(baby_medical.DELIVERY_TYPES)
    bt = next(t for t in TOOL_SCHEMAS if t["name"] == "set_member_blood_type")["input_schema"]["properties"]["blood_type"]
    assert bt["enum"] == list(baby_medical.BLOOD_TYPES)
    r = execute("log_member_health", {"member": "jaylin", "kind": "postpartum", "postpartum_kind": "mood_screen", "score": 6,
                                      "wording": "clinic words", "at": "2026-12-28T10:00"}, jaylin)
    assert r["at"].startswith("2026-12-28") and r["score"] == 6
    assert execute("log_member_health", {"kind": "vitals", "sys": 120, "dia": 80, "where": "gym"}, jaylin)["error"]
    assert execute("log_member_health", {"kind": "nope"}, jaylin)["error"]
    assert execute("log_member_health", {"kind": "vitals", "sys": 120, "dia": 80, "bogus": 1}, jaylin)["error"]
    rows = execute("get_member_timeline", {"member": "Jaylin", "kinds": ["postpartum"]}, jaylin)["rows"]
    assert len(rows) == 1
    assert execute("edit_member_health_record", {"id": r["id"], "score": 99}, jaylin)["error"]
    assert execute("hide_member_health_record", {"id": r["id"]}, jaylin)["hidden"] is True
    # the old baby tools are unchanged
    assert execute("get_baby_timeline", {}, anna)["rows"] == []


def test_routes_are_guarded_and_map_errors(anna, jaylin, guest):
    paths = {r.path for r in router.router.routes}
    assert {"/member", "/member/share", "/member/{member}/timeline", "/member/{member}/health/{kind}",
            "/member/{member}/records/{record_id}", "/member/{member}/documents"} <= paths
    out = router.member_health_add("me", "vitals", {"sys": 120, "dia": 80}, anna)
    assert out["sys"] == 120
    with pytest.raises(HTTPException) as e:
        router.member_health_add("me", "vitals", {"sys": 120, "dia": 80, "now": "x"}, anna)
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        router.member_health_add("me", "vitals", {"sys": 120, "dia": 80, "where": "gym"}, anna)
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        router.member_health_add("Anna", "vitals", {"sys": 120, "dia": 80}, guest)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        router.member_record_edit("me", out["id"], {"where": "gym"}, anna)
    assert e.value.status_code == 422
    assert router.member_share(router.ShareBody(share_with_spouse=True), anna)["share_with_spouse"] is True
    assert router.member_timeline("Anna", None, False, 500, None, jaylin)["total"] == 1
    assert router.member_list(jaylin)["members"][2]["member"] == "Anna"
    with pytest.raises(HTTPException) as e:
        router._not_guest(guest)
    assert e.value.status_code == 403


def test_adult_lab_note_edit_keeps_a_hand_set_flag(anna):
    lab = member_health.log_lab(anna, None, "TSH", "2.1", range="0.4-4.0", now=NOW)
    flagged = member_health.edit_record(anna, lab["id"], None, flagged=True)
    assert flagged["flagged"] is True
    again = member_health.edit_record(anna, lab["id"], None, note="repeat in March")
    assert again["flagged"] is True and again["note"] == "repeat in March"
    # a value edit re-checks the flag as before
    assert member_health.edit_record(anna, lab["id"], None, value="2.2")["flagged"] is False


def test_hidden_rows_stay_owner_only(anna, jaylin):
    rec = member_health.log_condition(anna, None, "Migraine", now=NOW)
    member_health.set_hidden(anna, rec["id"], None)
    member_health.set_share(anna, True)
    assert member_health.timeline(jaylin, "Anna", include_hidden=True)["total"] == 0
    assert member_health.timeline(anna, None, include_hidden=True)["total"] == 1
