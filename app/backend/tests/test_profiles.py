"""Profile pages (services/profiles_service.py, family rework 5d): one markdown
page per person, who may read and write it, dated notes, and the index."""

import pytest

from services import auth_service, contacts_service, profiles_service
from services.store import documents


@pytest.fixture()
def family(brain):
    from services import mod_store_service

    mod_store_service.mark_installed("contacts", by="test")
    mom = auth_service.create_user("mom@example.com", "password123", "Mom", role="admin")
    dad = auth_service.create_user("dad@example.com", "password123", "Dad")
    kid = auth_service.create_user("kid@example.com", "password123", "Kid")
    kid2 = auth_service.create_user("kid2@example.com", "password123", "Kid2")
    as_kid = {**kid, "feature_role": "kid"}
    as_kid2 = {**kid2, "feature_role": "kid"}
    return {"mom": mom, "dad": dad, "kid": as_kid, "kid2": as_kid2}


def test_add_note_writes_a_dated_line_under_notes(family):
    grandma = contacts_service.create_contact("_household", {"name": "Grandma"}, "Mom")
    profiles_service.write(family["mom"], grandma["id"], "# Grandma\n\nLoves roses.\n")
    page = profiles_service.add_note(family["mom"], grandma["id"], "Shoe size 7", "2026-02-01")
    page = profiles_service.add_note(family["dad"], grandma["id"], "Hip surgery", "2026-03-01")
    assert page["content"] == (
        "# Grandma\n\nLoves roses.\n\n## Notes\n\n"
        "- 2026-02-01: Shoe size 7\n- 2026-03-01: Hip surgery\n"
    )
    file = profiles_service.page_file("_household", grandma["id"])
    assert file.read_text() == page["content"]
    row = documents.get("profile", "_household", grandma["id"])
    assert row["title"] == "Grandma" and row["scope"] == "family"


def test_notes_go_before_a_later_section():
    content = "## Notes\n\n- 2026-01-01: a\n\n## Gifts\n\n- book\n"
    assert profiles_service.append_note(content, "b", "2026-01-02") == (
        "## Notes\n\n- 2026-01-01: a\n- 2026-01-02: b\n\n## Gifts\n\n- book\n"
    )


def test_a_family_members_own_page_is_theirs_and_the_parents(family):
    kid_self = contacts_service.create_self_contact("Kid")
    profiles_service.add_note(family["kid"], kid_self["id"], "Wants a bike", "2026-01-05")

    assert "bike" in profiles_service.read(family["mom"], kid_self["id"])["content"]
    assert "bike" in profiles_service.read(family["dad"], kid_self["id"])["content"]
    with pytest.raises(profiles_service.ProfileError) as exc:
        profiles_service.read(family["kid2"], kid_self["id"])
    assert exc.value.status == 404

    # A Parent (not an admin) may add notes on a kid's page too.
    assert profiles_service.read(family["dad"], kid_self["id"])["can_edit"] is True
    profiles_service.add_note(family["dad"], kid_self["id"], "Size 10 shoes", "2026-01-06")


def test_a_kid_reads_but_does_not_edit_a_parents_family_contact(family):
    plumber = contacts_service.create_contact("_household", {"name": "Plumber"}, "Mom")
    page = profiles_service.read(family["kid"], plumber["id"])
    assert page["can_edit"] is False
    with pytest.raises(profiles_service.ProfileError) as exc:
        profiles_service.add_note(family["kid"], plumber["id"], "x", "2026-01-01")
    assert exc.value.status == 403


def test_a_private_contacts_page_is_its_owners_only(family):
    secret = contacts_service.create_contact("Dad", {"name": "Jeweler"}, "Dad")
    profiles_service.add_note(family["dad"], secret["id"], "Ring size 6", "2026-01-01")
    with pytest.raises(profiles_service.ProfileError):
        profiles_service.read(family["mom"], secret["id"])


def test_empty_note_is_refused(family):
    grandma = contacts_service.create_contact("_household", {"name": "Grandma"}, "Mom")
    with pytest.raises(ValueError):
        profiles_service.add_note(family["mom"], grandma["id"], "   ", None)


def test_reconcile_indexes_a_page_written_outside_the_app(family):
    from services import documents_service
    from services.file_service import write_markdown

    grandma = contacts_service.create_contact("_household", {"name": "Grandma"}, "Mom")
    write_markdown(profiles_service.page_file("_household", grandma["id"]), "Hand-written page")
    documents_service.reconcile()
    row = documents.get("profile", "_household", grandma["id"])
    assert row is not None and row["title"] == "Grandma"

    profiles_service.page_file("_household", grandma["id"]).unlink()
    documents_service.reconcile()
    assert documents.get("profile", "_household", grandma["id"]) is None


def test_routes_pass_on_the_rules(family):
    from fastapi import HTTPException

    from module_packages.contacts.backend.router import (
        ProfileNote,
        ProfilePage,
        add_profile_note,
        get_profile_page,
        put_profile_page,
    )

    grandma = contacts_service.create_contact("_household", {"name": "Grandma"}, "Mom")
    put_profile_page(grandma["id"], ProfilePage(content="Hi"), current_user=family["mom"])
    page = add_profile_note(
        grandma["id"], ProfileNote(text="Tea", date="2026-01-01"), current_user=family["mom"]
    )
    assert page["content"].endswith("- 2026-01-01: Tea\n")
    assert get_profile_page(grandma["id"], current_user=family["kid"])["can_edit"] is False
    with pytest.raises(HTTPException) as exc:
        add_profile_note(grandma["id"], ProfileNote(text="x"), current_user=family["kid"])
    assert exc.value.status_code == 403


def test_a_note_without_a_date_takes_the_writers_own_day(family, monkeypatch):
    from datetime import date

    from services import auth_service

    monkeypatch.setattr(auth_service, "today_for_user", lambda name: date(2026, 1, 9))
    grandma = contacts_service.create_contact("_household", {"name": "Grandma"}, "Mom")
    page = profiles_service.add_note(family["mom"], grandma["id"], "Called")
    assert page["content"].endswith("- 2026-01-09: Called\n")
