"""Router-level tests for module_packages/notes/backend/router.py — the
first-ever HTTP-layer coverage of this router (notes_service.py's own CRUD/
sharing logic is already covered by tests/test_notes_service.py and
tests/test_notes_sharing.py; this file is about the router's own body
logic: access-level gating via _resolve(), 404/403/409 handling, and the
sharing handshake end to end through the real endpoint functions).

Endpoint functions are called directly with a pre-resolved user dict,
matching this test suite's established convention
(see test_household_router.py/test_mod_store_router.py) — Depends(_require_notes) is bypassed the same way
Depends(require_admin) already is elsewhere; this file tests the endpoints'
own body logic, not the require_module dependency chain itself (untested
anywhere in this suite today, a pre-existing, systemic gap this conversion
isn't scoped to close)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import pytest
from fastapi import HTTPException

from module_packages.notes.backend.router import (
    ArchiveRequest,
    BulkDeleteItem,
    BulkDeleteRequest,
    FolderCreate,
    MoveItem,
    NoteCreate,
    NoteUpdate,
    ScopeRequest,
    bulk_delete_notes,
    create_folder,
    create_note,
    delete_note,
    get_note,
    list_notes,
    move_item,
    set_archived,
    set_scope,
    update_note,
)


@pytest.fixture()
def users(brain):
    from services import auth_service

    alice = auth_service.create_user("alice@example.com", "password123", "Alice", role="admin")
    bob = auth_service.create_user("bob@example.com", "password123", "Bob")
    yield {"alice": alice, "bob": bob}


def test_create_and_list_notes(users):
    create_note(NoteCreate(path="Recipe", content="eggs"), users["alice"])

    result = list_notes(users["alice"])

    assert len(result) == 1
    assert result[0]["path"] == "Recipe"


def test_get_note_404_when_missing(users):
    with pytest.raises(HTTPException) as exc:
        get_note("Nope", users["alice"])
    assert exc.value.status_code == 404


def test_update_note_content(users):
    create_note(NoteCreate(path="Recipe", content="one egg"), users["alice"])

    result = update_note("Recipe", NoteUpdate(content="two eggs"), users["alice"])

    assert result["content"] == "two eggs"


def test_delete_note(users):
    create_note(NoteCreate(path="Recipe", content="eggs"), users["alice"])

    result = delete_note("Recipe", users["alice"])

    assert result == {"ok": True}
    # list_notes self-seeds a "Getting Started" note (notes_service's own
    # create_default=True) — check the deleted note specifically, not that
    # the list is empty.
    assert not any(n["path"] == "Recipe" for n in list_notes(users["alice"]))


def test_bulk_delete_notes_and_folders(users):
    create_note(NoteCreate(path="A"), users["alice"])
    create_note(NoteCreate(path="B"), users["alice"])
    create_folder(FolderCreate(path="Empty Folder"), users["alice"])

    result = bulk_delete_notes(
        BulkDeleteRequest(
            items=[
                BulkDeleteItem(path="A", type="note"),
                BulkDeleteItem(path="B", type="note"),
                BulkDeleteItem(path="Empty Folder", type="folder"),
            ]
        ),
        users["alice"],
    )

    assert set(result["deleted"]) == {"A", "B", "Empty Folder"}
    assert result["failed"] == []


def test_bulk_delete_drops_items_nested_under_a_selected_folder(users):
    """Selecting a folder does not implicitly select its descendants in the
    UI, but if both are selected anyway, the nested one is dropped rather
    than attempted twice — delete_folder() already cascades."""
    create_folder(FolderCreate(path="Projects"), users["alice"])
    create_note(NoteCreate(path="Projects/Plan"), users["alice"])

    result = bulk_delete_notes(
        BulkDeleteRequest(
            items=[
                BulkDeleteItem(path="Projects", type="folder"),
                BulkDeleteItem(path="Projects/Plan", type="note"),
            ]
        ),
        users["alice"],
    )

    assert result["deleted"] == ["Projects"]
    assert result["failed"] == []
    with pytest.raises(HTTPException):
        get_note("Projects/Plan", users["alice"])


def test_bulk_delete_reports_partial_failure(users):
    create_note(NoteCreate(path="Real"), users["alice"])

    result = bulk_delete_notes(
        BulkDeleteRequest(
            items=[
                BulkDeleteItem(path="Real", type="note"),
                BulkDeleteItem(path="Nope", type="note"),
            ]
        ),
        users["alice"],
    )

    assert result["deleted"] == ["Real"]
    assert result["failed"] == [{"path": "Nope", "error": "Not found"}]


def test_create_note_duplicate_path_409(users):
    create_note(NoteCreate(path="Recipe", content="eggs"), users["alice"])

    with pytest.raises(HTTPException) as exc:
        create_note(NoteCreate(path="Recipe", content="more eggs"), users["alice"])
    assert exc.value.status_code == 409


def test_create_folder_and_move_note_into_it(users):
    create_folder(FolderCreate(path="Cooking"), users["alice"])
    create_note(NoteCreate(path="Recipe", content="eggs"), users["alice"])

    result = move_item(
        MoveItem(from_path="Recipe", to_path="Cooking/Recipe", type="note"), users["alice"]
    )

    assert result["to_path"] == "Cooking/Recipe"


def test_a_family_note_is_seen_by_everyone_and_stays_in_its_authors_notes(users):
    """`pool: true` is the older spelling of scope "family"; both make a
    family note in the author's own folder (no separate pool any more)."""
    created = create_note(NoteCreate(path="Chores", content="trash day", pool=True), users["bob"])
    create_note(NoteCreate(path="Wifi", content="on the fridge", scope="family"), users["alice"])
    create_note(NoteCreate(path="Diary", content="private"), users["alice"])

    assert created["scope"] == "family" and created["owner"] == "Bob"
    bobs = {n["path"]: n for n in list_notes(users["bob"])}
    assert bobs["Chores"]["scope"] == "family" and "_owner" not in bobs["Chores"]
    assert bobs["Wifi"]["_owner"] == "Alice" and bobs["Wifi"]["scope"] == "family"
    assert "Diary" not in bobs
    assert get_note("Wifi", users["bob"])["content"] == "on the fridge"


def test_guests_cannot_make_family_notes(users):
    guest = {**users["bob"], "feature_role": "guest"}
    with pytest.raises(HTTPException) as exc:
        create_note(NoteCreate(path="Guest note", scope="family"), guest)
    assert exc.value.status_code == 403


def test_archive_and_unarchive_note(users):
    create_note(NoteCreate(path="Old", content=""), users["alice"])

    set_archived(ArchiveRequest(path="Old", archived=True), users["alice"])
    assert list_notes(users["alice"]) == []
    assert len(list_notes(users["alice"], include_archived=True)) == 1

    set_archived(ArchiveRequest(path="Old", archived=False), users["alice"])
    assert len(list_notes(users["alice"])) == 1


def test_only_the_author_changes_who_sees_a_note(users):
    create_note(NoteCreate(path="Recipe", content="eggs"), users["alice"])

    # Bob can't see it, so he can't share it either.
    with pytest.raises(HTTPException) as exc:
        set_scope(ScopeRequest(path="Recipe", scope="family"), users["bob"])
    assert exc.value.status_code == 404

    assert set_scope(ScopeRequest(path="Recipe", scope="family"), users["alice"])["changed"] == 1
    assert any(n["path"] == "Recipe" for n in list_notes(users["bob"]))

    # Bob is a Parent: he may edit a family note, but not take it private.
    assert update_note("Recipe", NoteUpdate(content="two eggs"), users["bob"])["content"] == (
        "two eggs"
    )
    with pytest.raises(HTTPException) as exc:
        set_scope(ScopeRequest(path="Recipe", scope="private"), users["bob"])
    assert exc.value.status_code == 403

    set_scope(ScopeRequest(path="Recipe", scope="private"), users["alice"])
    assert not any(n["path"] == "Recipe" for n in list_notes(users["bob"]))


def test_a_kid_reads_a_family_note_but_cannot_change_it(users):
    kid = {**users["bob"], "feature_role": "kid"}
    create_note(NoteCreate(path="House rules", content="be kind", scope="family"), users["alice"])

    assert get_note("House rules", kid)["content"] == "be kind"
    with pytest.raises(HTTPException) as exc:
        update_note("House rules", NoteUpdate(content="no rules"), kid)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        delete_note("House rules", kid)
    assert exc.value.status_code == 403


def test_sharing_a_folder_shares_every_note_in_it(users):
    create_folder(FolderCreate(path="Trips"), users["alice"])
    create_note(NoteCreate(path="Trips/Lake", content="pack towels"), users["alice"])
    create_note(NoteCreate(path="Trips/2027/Coast", content="book early"), users["alice"])
    create_note(NoteCreate(path="Other", content="not in the folder"), users["alice"])

    assert set_scope(ScopeRequest(path="Trips", scope="family"), users["alice"])["changed"] == 2

    seen = {n["path"] for n in list_notes(users["bob"])}
    assert {"Trips", "Trips/Lake", "Trips/2027", "Trips/2027/Coast"} <= seen
    assert "Other" not in seen


def test_the_list_gives_each_note_its_first_line_and_when_it_changed(users):
    """The notes list (Apple Notes style, 2026-11-30) shows a first-line
    preview and the time a note changed without opening it; the fields the
    list had before stay as they were."""
    create_folder(FolderCreate(path="Cooking"), users["alice"])
    create_note(
        NoteCreate(path="Cooking/Chili", content="# Chili\n\n- **2 lb** ground beef\n- onion"),
        users["alice"],
    )
    create_note(NoteCreate(path="Empty", content=""), users["alice"])
    create_note(
        NoteCreate(path="Wifi", content="Router in the hall", scope="family"), users["alice"]
    )

    mine = {n["path"]: n for n in list_notes(users["alice"])}
    chili = mine["Cooking/Chili"]
    assert chili["preview"] == "2 lb ground beef"
    assert chili["modified_at"] and chili["name"] == "Chili" and chili["type"] == "note"
    assert {"archived", "tags", "scope", "owner", "_access"} <= set(chili)
    assert mine["Empty"]["preview"] == ""
    assert "preview" not in mine["Cooking"]

    # Someone else's family note carries its preview too.
    bobs = {n["path"]: n for n in list_notes(users["bob"])}
    assert bobs["Wifi"]["preview"] == "Router in the hall"


def test_a_preview_is_one_short_plain_line():
    from services.notes_service import preview_of

    assert preview_of("---\ntitle: Trip\n---\n\n## Packing\nsunscreen") == "Packing"
    assert preview_of("```\ncode\n```", "x") == "code"
    assert preview_of("1. first thing\n2. second") == "first thing"
    assert preview_of("> quoted `bit`") == "quoted bit"
    long = preview_of("word " * 100)
    assert len(long) == 140 and long.endswith("…")
