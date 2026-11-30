"""Notes are Mine or Family: who sees and who may change a note in someone
else's folder, folders, the family store, and path-traversal rejection."""

import pytest

from services import notes_service as notes
from services.store import documents


@pytest.fixture(autouse=True)
def users(brain, monkeypatch):
    from services import auth_service

    roster = [
        {"name": "Owner", "role": "admin"},
        {"name": "Worker", "role": "member"},
    ]
    monkeypatch.setattr(auth_service, "list_users", lambda: roster)
    return roster


def _acc(viewer, path, role="member", admin=False, store="Owner"):
    return notes.resolve_access(viewer, role, admin, store, path)


def test_a_private_note_is_invisible_to_everyone_else(brain):
    notes.create_note("Owner", "Diary", "mine")
    assert _acc("Owner", "Diary") == "edit"
    assert _acc("Worker", "Diary") is None
    assert _acc("Worker", "Diary", role="kid") is None
    assert not any(
        i["path"] == "Diary" for i in notes.list_visible_notes("Worker", "member", False)
    )


def test_a_family_note_parents_edit_everyone_else_reads(brain):
    notes.create_note("Owner", "Wifi", "on the fridge")
    assert notes.set_scope("Owner", "Wifi", "family") == 1
    assert notes.set_scope("Owner", "Wifi", "family") == 0  # already family

    assert _acc("Worker", "Wifi", role="member") == "edit"
    assert _acc("Worker", "Wifi", role="kid") == "read"
    assert _acc("Worker", "Wifi", role="guest") == "read"
    assert _acc("Worker", "Wifi", role="kid", admin=True) == "edit"

    notes.set_scope("Owner", "Wifi", "private")
    assert _acc("Worker", "Wifi") is None


def test_a_folder_is_family_when_something_in_it_is(brain):
    notes.create_folder("Owner", "Projects")
    notes.create_note("Owner", "Projects/Plan", "shared")
    notes.create_note("Owner", "Projects/Budget", "not shared")
    notes.set_scope("Owner", "Projects/Plan", "family")

    assert _acc("Worker", "Projects") == "edit"
    assert _acc("Worker", "Projects/Plan") == "edit"
    assert _acc("Worker", "Projects/Budget") is None
    seen = {i["path"] for i in notes.list_visible_notes("Worker", "kid", False)}
    assert "Projects" in seen and "Projects/Plan" in seen
    assert "Projects/Budget" not in seen


def test_sharing_a_whole_folder_and_taking_it_back(brain):
    notes.create_note("Owner", "Trips/Lake", "a")
    notes.create_note("Owner", "Trips/Coast", "b")
    assert notes.set_scope("Owner", "Trips", "family") == 2
    assert notes.note_scope("Owner", "Trips/Lake") == "family"
    assert notes.set_scope("Owner", "Trips", "private") == 2
    assert notes.note_scope("Owner", "Trips") == "private"


def test_notes_in_the_family_store_are_always_family(brain):
    notes.create_note("_household", "Chores", "x")
    assert _acc("Owner", "Chores", admin=True, store="_household") == "edit"
    assert _acc("Worker", "Chores", role="kid", store="_household") == "read"
    with pytest.raises(ValueError, match="belong to the family"):
        notes.set_scope("_household", "Chores", "private")


def test_list_visible_marks_scope_owner_and_access(brain):
    notes.create_note("Owner", "Doc", "x")
    notes.create_note("Worker", "Own", "y")
    notes.set_scope("Owner", "Doc", "family")

    visible = {i["path"]: i for i in notes.list_visible_notes("Worker", "kid", False)}
    assert visible["Doc"]["_owner"] == "Owner" and visible["Doc"]["_access"] == "read"
    assert visible["Doc"]["scope"] == "family" and visible["Doc"]["owner"] == "Owner"
    assert visible["Own"]["scope"] == "private" and "_owner" not in visible["Own"]

    mine = {i["path"]: i for i in notes.list_visible_notes("Owner", "member", True)}
    assert mine["Doc"]["scope"] == "family" and mine["Doc"]["_access"] == "edit"


def test_a_shared_note_keeps_its_scope_through_a_rename(brain):
    notes.create_note("Owner", "Draft", "x")
    notes.set_scope("Owner", "Draft", "family")
    notes.move_item("Owner", "Draft", "Final", "note")
    assert _acc("Worker", "Final", role="kid") == "read"
    assert documents.get("note", "Owner", "Final")["scope"] == "family"


def test_find_note_store_rejects_traversal(brain):
    with pytest.raises(ValueError):
        notes.find_note_store("Owner", "member", False, "../../etc/passwd")


def test_set_scope_validates(brain):
    with pytest.raises(ValueError, match="Not found"):
        notes.set_scope("Owner", "Nope", "family")
    notes.create_note("Owner", "N", "x")
    with pytest.raises(ValueError, match="scope must be"):
        notes.set_scope("Owner", "N", "everyone")
