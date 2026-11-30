"""The library: pages indexed from Library/ folders, search and read for the
AI with the right people, and the folder import."""

import os

import pytest

from module_packages.family.backend import agent_tools
from services import documents_service, library_service
from services.store import documents

MOM = {"name": "Mom", "role": "admin", "feature_role": "member"}
KID = {"name": "Kid", "role": "member", "feature_role": "kid"}
GUEST = {"name": "Gran", "role": "member", "feature_role": "guest"}


def _page(store, path, text):
    file = library_service.library_root(store) / f"{path}.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    return file


@pytest.fixture()
def shelf(brain):
    _page(
        "_household",
        "family/rhythm",
        "---\nlast_updated: 2026-11-28\nstatus: active\n---\n# Our week\n\nChurch on Sunday, "
        "family night on Friday.",
    )
    _page("_household", "family/places", "# Places\n\nThe lake park is a favourite.")
    _page("Mom", "people/mom/story", "# My story\n\nGrew up near the lake. Private notes.")
    documents_service.reconcile_store("_household")
    documents_service.reconcile_store("Mom")
    return brain


def test_reconcile_indexes_library_pages_with_their_front_matter(shelf):
    row = documents.get("library", "_household", "family/rhythm")
    assert row["title"] == "Our week" and row["status"] == "active"
    assert row["meta"]["last_updated"] == "2026-11-28" and row["scope"] == "family"
    assert documents.get("library", "Mom", "people/mom/story")["scope"] == "private"


def test_search_respects_who_may_read(shelf):
    mom = {r["path"]: r for r in library_service.search(MOM, "lake")}
    assert set(mom) == {"family/places", "people/mom/story"}
    assert mom["family/places"]["family"] is True and "lake" in mom["family/places"]["snippet"]
    assert [r["path"] for r in library_service.search(KID, "lake")] == ["family/places"]
    assert library_service.search(GUEST, "lake") == []  # guests don't read the family library


def test_read_and_the_ai_tools(shelf):
    page = agent_tools.execute("library_read", {"path": "family/rhythm"}, KID)
    assert page["title"] == "Our week" and page["fields"]["status"] == "active"
    assert "error" in agent_tools.execute("library_read", {"path": "people/mom/story"}, KID)
    assert agent_tools.execute("library_read", {"path": "people/mom/story"}, MOM)["family"] is False
    assert "error" in agent_tools.execute("library_read", {"path": "../../_system/auth"}, MOM)
    found = agent_tools.execute("library_search", {"query": "church"}, MOM)
    assert [r["path"] for r in found] == ["family/rhythm"]


def test_import_folder_copies_indexes_and_keeps_local_changes(brain, tmp_path):
    source = tmp_path / "shelf"
    (source / "family").mkdir(parents=True)
    (source / "sources" / "raw").mkdir(parents=True)
    (source / "family" / "kids.md").write_text("# Kids\n\nBaby due in January.")
    (source / "README.md").write_text("# Shelf")
    (source / "sources" / "raw" / "dump.md").write_text("left out")
    (source / ".hidden.md").write_text("left out")

    first = library_service.import_folder(source, "Mom", exclude=("sources",))
    assert sorted(first["copied"]) == ["README.md", "family/kids.md"]
    assert sorted(first["skipped"]) == [".hidden.md", "sources/raw/dump.md"]
    assert library_service.search(MOM, "baby")[0]["path"] == "family/kids"

    # Someone edits the library copy; a second import must not overwrite it.
    edited = library_service.library_root("Mom") / "family" / "kids.md"
    edited.write_text("# Kids\n\nEdited in the app.")
    os.utime(edited, (1_900_000_000, 1_900_000_000))
    (source / "family" / "kids.md").write_text("# Kids\n\nNewer from the source.")
    second = library_service.import_folder(source, "Mom", exclude=("sources",))
    assert second["kept_local_changes"] == ["family/kids.md"]
    assert "Edited in the app" in edited.read_text()
    assert "README.md" in second["copied"]  # unchanged locally, so refreshed


def test_memory_files_are_indexed(brain):
    root = brain / "USERS" / "Mom"
    root.mkdir(parents=True)
    (root / "Long_Term_Memory.md").write_text("Prefers mornings for appointments.")
    documents_service.reconcile_store("Mom")
    assert [r["path"] for r in documents.search("mornings", ["Mom"], ("memory",))] == [
        "Long_Term_Memory"
    ]
