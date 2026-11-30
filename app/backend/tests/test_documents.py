"""The documents index: front matter, indexing on save, rename keeps tags,
search, reconcile with files changed outside the app, and the import of the
old side files."""

import os

import testkit
from migrations import importer
from module_packages.journal.backend import service as journal
from services import auth_service, documents_service, notes_service
from services.documents_service import parse_front_matter, title_of
from services.file_service import write_json
from services.store import documents

# --- front matter ------------------------------------------------------------


def test_front_matter_is_read_when_present():
    text = (
        "---\n"
        "title: Trip plan\n"
        "status: draft\n"
        "last_updated: 2026-11-30\n"
        "tags: [travel, summer]\n"
        "people:\n"
        "  - Mom\n"
        '  - "Dad"\n'
        "# a comment\n"
        "---\n"
        "# Heading\n\nBody text.\n"
    )
    fields, body = parse_front_matter(text)
    assert fields == {
        "title": "Trip plan",
        "status": "draft",
        "last_updated": "2026-11-30",
        "tags": ["travel", "summer"],
        "people": ["Mom", "Dad"],
    }
    assert body.startswith("# Heading")
    assert title_of("Folder/file-name", body, fields) == "Trip plan"


def test_a_file_without_front_matter_is_just_its_text():
    assert parse_front_matter("# Shopping\n\n- milk") == ({}, "# Shopping\n\n- milk")
    assert parse_front_matter("") == ({}, "")
    # A horizontal rule further down is not front matter.
    assert parse_front_matter("Intro\n---\nmore")[0] == {}
    assert title_of("Lists/Shopping", "# Groceries\n", {}) == "Groceries"
    assert title_of("Lists/Shopping", "no heading here", {}) == "Shopping"


def test_odd_front_matter_never_raises():
    fields, body = parse_front_matter("---\n: nothing\njust words\nkey:\n---\ntext")
    assert fields == {"key": None} and body == "text"


# --- notes ---------------------------------------------------------------------


def test_saving_a_note_indexes_it_and_search_finds_words_and_title_parts(brain):
    notes_service.create_note("Ann", "Recipes/Pancakes", "Flour, eggs and buttermilk.")
    notes_service.create_note("Ann", "Garage", "The lawnmower needs a new blade.")
    notes_service.create_note("Bo", "Secret", "Buttermilk surprise.")

    found = documents.search("buttermilk", ["Ann"], ("note",))
    assert [(r["path"], r["store"]) for r in found] == [("Recipes/Pancakes", "Ann")]
    assert [r["path"] for r in documents.search("panc", ["Ann"], ("note",))] == ["Recipes/Pancakes"]
    assert documents.search("buttermilk", [], ("note",)) == []

    notes_service.update_note("Ann", "Garage", "Sold the lawnmower. Bought buttermilk.")
    assert {r["path"] for r in documents.search("buttermilk", ["Ann"], ("note",))} == {
        "Recipes/Pancakes",
        "Garage",
    }


def test_renaming_a_note_keeps_its_tags_archive_state_and_id(brain):
    """This was lost before: tags and archived were keyed by path in side
    files that a rename never updated."""
    notes_service.create_note("Ann", "Draft", "text")
    notes_service.set_note_tags("Ann", "Draft", ["ideas"])
    notes_service.set_archived("Ann", "Draft", True)
    doc_id = documents.get("note", "Ann", "Draft")["id"]

    notes_service.move_item("Ann", "Draft", "Projects/Final", "note")

    row = documents.get("note", "Ann", "Projects/Final")
    assert row["id"] == doc_id and row["tags"] == ["ideas"] and row["archived"] is True
    assert notes_service.get_note_tags("Ann", "Projects/Final") == ["ideas"]
    assert documents.get("note", "Ann", "Draft") is None


def test_renaming_a_folder_moves_everything_under_it(brain):
    notes_service.create_note("Ann", "Old/One", "1")
    notes_service.create_note("Ann", "Old/Deep/Two", "2")
    notes_service.create_note("Ann", "Older", "not inside Old")
    notes_service.set_note_tags("Ann", "Old/Deep/Two", ["keep"])
    notes_service.set_archived("Ann", "Old", True)  # the folder itself

    notes_service.move_item("Ann", "Old", "New", "folder")

    assert notes_service.load_note_tags("Ann") == {"New/Deep/Two": ["keep"]}
    assert notes_service.load_archived("Ann") == ["New"]
    listed = {i["path"]: i for i in notes_service.list_notes("Ann", include_archived=True)}
    assert listed["New/One"]["archived"] is True  # a folder's archive covers what is in it
    assert listed["Older"]["archived"] is False


def test_deleting_removes_the_index_rows(brain):
    notes_service.create_note("Ann", "Box/A", "a")
    notes_service.create_note("Ann", "Box/B", "b")
    notes_service.create_note("Ann", "Loose", "c")
    notes_service.set_note_tags("Ann", "Box", ["folder-tag"])

    notes_service.delete_note("Ann", "Loose", deleted_by="Ann")
    notes_service.delete_folder("Ann", "Box", deleted_by="Ann")

    assert documents.rows("Ann", ("note", "folder")) == []


# --- journal -------------------------------------------------------------------


def test_journal_entries_are_indexed_with_their_date_and_tags(brain):
    journal.upsert_entry("Ann", "2026-11-30", "Walked to the lake.")
    journal.set_entry_tags("Ann", "2026-11-30", ["outdoors"])

    row = documents.get("journal", "Ann", "2026-11-30")
    assert str(row["journal_date"]) == "2026-11-30" and row["tags"] == ["outdoors"]
    assert journal.list_entries("Ann")[0]["tags"] == ["outdoors"]
    assert [r["path"] for r in documents.search("lake", ["Ann"], ("journal",))] == ["2026-11-30"]

    journal.delete_entry("Ann", "2026-11-30", deleted_by="Ann")
    assert documents.get("journal", "Ann", "2026-11-30") is None


# --- reconcile -----------------------------------------------------------------


def test_reconcile_picks_up_files_changed_outside_the_app(brain):
    notes_service.create_note("Ann", "Kept", "old words")
    notes_service.set_note_tags("Ann", "Kept", ["stays"])
    notes_service.create_note("Ann", "Gone", "will be deleted by hand")
    notes_root = brain / "USERS" / "Ann" / "Notes"

    (notes_root / "Kept.md").write_text("---\nstatus: final\n---\nbrand new words")
    os.utime(notes_root / "Kept.md", (1_900_000_000, 1_900_000_000))
    (notes_root / "Gone.md").unlink()
    (notes_root / "Dropped In").mkdir()
    (notes_root / "Dropped In" / "By Hand.md").write_text("written in a text editor")
    (brain / "USERS" / "Ann" / "Journal").mkdir(parents=True)
    (brain / "USERS" / "Ann" / "Journal" / "2026-11-29.md").write_text(
        "typed straight into the file"
    )
    (brain / "USERS" / "Ann" / "Journal" / "not-a-date.md").write_text("ignored")

    counts = documents_service.reconcile_store("Ann")

    assert counts == {"indexed": 3, "removed": 1}
    kept = documents.get("note", "Ann", "Kept")
    assert kept["tags"] == ["stays"] and kept["meta"] == {"status": "final"}
    assert [r["path"] for r in documents.search("brand", ["Ann"], ("note",))] == ["Kept"]
    assert documents.search("old", ["Ann"], ("note",)) == []
    assert documents.get("note", "Ann", "Gone") is None
    assert documents.get("note", "Ann", "Dropped In/By Hand") is not None
    assert documents.get("journal", "Ann", "2026-11-29") is not None
    assert documents.get("journal", "Ann", "not-a-date") is None
    assert documents_service.reconcile_store("Ann") == {"indexed": 0, "removed": 0}


# --- import, account deletion ---------------------------------------------------


def test_import_carries_over_the_old_side_files(brain):
    testkit.legacy_user(brain, "Mom")
    notes_root = brain / "USERS" / "Mom" / "Notes"
    (notes_root / "House").mkdir(parents=True)
    (notes_root / "House" / "Paint colors.md").write_text("Kitchen: warm white")
    (notes_root / "Old idea.md").write_text("never mind")
    write_json(
        notes_root / "_tags.json",
        {"tags": {"House/Paint colors": ["home"], "House": ["projects"], "Missing": ["x"]}},
    )
    write_json(notes_root / "_archive.json", {"archived": ["Old idea", "Missing too"]})
    journal_root = brain / "USERS" / "Mom" / "Journal"
    journal_root.mkdir(parents=True)
    (journal_root / "2026-10-01.md").write_text("First frost.")
    write_json(journal_root / "_tags.json", {"tags": {"2026-10-01": ["weather"]}})
    pool = brain / "USERS" / "_household" / "Notes"
    pool.mkdir(parents=True)
    (pool / "Wifi.md").write_text("Password is on the fridge")

    importer.run(brain)

    assert notes_service.get_note_tags("Mom", "House/Paint colors") == ["home"]
    assert notes_service.get_note_tags("Mom", "House") == ["projects"]
    assert notes_service.load_archived("Mom") == ["Old idea"]
    assert journal.get_entry_tags("Mom", "2026-10-01") == ["weather"]
    wifi = documents.get("note", "_household", "Wifi")
    assert wifi["scope"] == "family"
    assert documents.get("note", "Mom", "Old idea")["scope"] == "private"
    assert [r["path"] for r in documents.search("frost", ["Mom"], ("journal",))] == ["2026-10-01"]
    counts = importer.state()["families"]["documents"]["counts"]
    assert counts == {"notes": 3, "journal_entries": 1, "tagged": 3, "archived": 1}


def test_deleting_an_account_removes_its_document_rows(brain):
    ann = auth_service.create_user("ann@example.com", "password1", "Ann")
    notes_service.create_note("Ann", "Mine", "text")
    notes_service.create_note("Bo", "Bo note", "text")

    auth_service.delete_user(ann["id"])

    assert documents.rows("Ann", ("note",)) == []
    assert len(documents.rows("Bo", ("note",))) == 1


def test_import_turns_old_note_shares_into_mine_or_family_without_widening(brain):
    from services import suggestions_service

    testkit.legacy_user(brain, "Mom", role="admin")
    testkit.legacy_user(brain, "Kid")
    notes_root = brain / "USERS" / "Mom" / "Notes"
    (notes_root / "Trips").mkdir(parents=True)
    (notes_root / "Trips" / "Lake.md").write_text("towels")
    (notes_root / "Wifi.md").write_text("on the fridge")
    (notes_root / "Gift ideas.md").write_text("for Kid's birthday")
    (notes_root / "Unshared.md").write_text("private")
    write_json(
        notes_root / "_shares.json",
        {
            "shares": {
                "Wifi": {"shared_with": [{"target": "household", "access": "read"}]},
                "Trips": {"shared_with": [{"target": "household", "access": "edit"}]},
                "Gift ideas": {"shared_with": [{"target": "Kid", "access": "read"}]},
                "Gone": {"shared_with": [{"target": "household", "access": "read"}]},
                "Unshared": {"shared_with": []},
            }
        },
    )

    importer.run(brain)

    assert notes_service.note_scope("Mom", "Wifi") == "family"
    assert notes_service.note_scope("Mom", "Trips/Lake") == "family"
    assert notes_service.note_scope("Mom", "Gift ideas") == "private"  # never wider than before
    assert notes_service.note_scope("Mom", "Unshared") == "private"
    titles_mom = [n["title"] for n in suggestions_service.get_notifications("Mom")]
    titles_kid = [n["title"] for n in suggestions_service.get_notifications("Kid")]
    assert "Some of your notes are private again" in titles_mom
    assert "Some notes are no longer shared with you" in titles_kid
    counts = importer.state()["families"]["documents"]["counts"]
    assert counts["made_family"] == 2 and counts["unshared"] == 1
