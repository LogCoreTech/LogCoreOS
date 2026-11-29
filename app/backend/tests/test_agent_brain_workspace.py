"""The agent's Brain file tools never reach a user's old `Business/` folder.
That folder (left on disk after the Business workspace was removed,
2026-11-15) is nested inside the personal root (USERS/{name}/Business/), so a
list/read/search/write would otherwise walk straight into it. These are
permanent regression tests for the skip guards in agent_service."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.agent_service import _execute_tool
from services.file_service import user_path, write_markdown

USER = {"name": "Alice", "disabled_modules": []}


def _seed():
    base = user_path("Alice")
    write_markdown(base / "Notes" / "home.md", "personal note")
    write_markdown(base / "Business" / "Notes" / "work.md", "business note")


def test_personal_list_and_search_skip_business(brain):
    _seed()
    paths = {f["path"] for f in _execute_tool("list_brain_files", {}, USER)}
    assert "Notes/home.md" in paths
    assert not any(p.startswith("Business") for p in paths)
    hits = _execute_tool("search_brain", {"query": "business note"}, USER)
    assert not hits


def test_personal_read_cannot_reach_into_business(brain):
    _seed()
    denied = _execute_tool("read_brain_file", {"path": "Business/Notes/work.md"}, USER)
    assert denied == {"error": "Access denied"}


def test_asking_for_the_business_workspace_does_not_open_the_old_folder(brain):
    """A stale client still passing workspace="business" gets the personal
    space, never the leftover Business/ folder."""
    _seed()
    missing = _execute_tool("read_brain_file", {"path": "Notes/work.md"}, USER)
    assert "business note" not in str(missing)
    _execute_tool("write_brain_file", {"path": "Notes/work.md", "content": "updated"}, USER)
    assert (user_path("Alice") / "Business" / "Notes" / "work.md").read_text() == "business note"


def test_personal_write_cannot_target_business_root(brain):
    _seed()
    result = _execute_tool(
        "write_brain_file", {"path": "Business/Notes/work.md", "content": "x"}, USER
    )
    assert "error" in result
