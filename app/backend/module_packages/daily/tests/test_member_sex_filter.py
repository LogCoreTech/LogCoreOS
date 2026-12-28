"""Health screen filter (0.13.16): the timeline says the person's sex (from their Contacts record) and which
items fit one sex only; the screen hides the others. Saved records are never hidden or dropped."""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest

from module_packages.daily.backend import member_health
from services import auth_service, contacts_service

NOW = datetime(2026, 12, 25, 22, 0, tzinfo=timezone.utc)


@pytest.fixture()
def anna(brain):
    return auth_service.create_user("anna@example.com", "password123", "Anna", role="admin", timezone="America/Chicago")


def test_rules_list_is_exactly_these_two():
    assert member_health.SEX_ONLY == {"postpartum": "female", "lab:psa": "male"}


@pytest.mark.parametrize("raw,want", [("female", "female"), ("male", "male"), ("Female", "female"), ("", ""), ("other", ""), (None, "")])
def test_sex_comes_from_the_contact_and_unknown_is_blank(anna, monkeypatch, raw, want):
    monkeypatch.setattr(contacts_service, "get_self_contact", lambda *a, **k: {"gender": raw})
    assert member_health.sex_of("Anna") == want


def test_no_contact_means_show_everything(anna, monkeypatch):
    monkeypatch.setattr(contacts_service, "get_self_contact", lambda *a, **k: None)
    assert member_health.sex_of("Anna") == ""


def test_timeline_carries_sex_and_never_drops_saved_records(anna, monkeypatch):
    member_health.log_postpartum(anna, kind="checkup_6wk", now=NOW)
    monkeypatch.setattr(contacts_service, "get_self_contact", lambda *a, **k: {"gender": "male"})
    out = member_health.timeline(anna)
    assert out["sex"] == "male" and out["sex_only"]["postpartum"] == "female"
    assert any(r["kind"] == "postpartum" for r in out["rows"])  # saved record still listed
    # the server still accepts the entry: this is a screen filter only
    member_health.log_lab(anna, test="psa", value="1.0", now=NOW)
