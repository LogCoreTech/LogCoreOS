"""GET/PUT /brain/files/{path} resolve inside the user's own folder.

The Business workspace was removed (2026-11-15), but old `Business/` folders
stay on disk, unread: they live INSIDE each user's personal folder
(brain/USERS/{name}/Business/), so a naive recursive walk would surface them
as the user's own notes. These are the permanent regression tests that
guarantee that never happens (routers/brain.py `_ALWAYS_SKIP`).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import HTTPException

from routers import brain
from services import auth_service
from services.file_service import user_path, write_markdown


@pytest.fixture()
def carol(brain):
    user = auth_service.create_user("carol@example.com", "password123", "Carol")
    return auth_service.get_user_by_id(user["id"])


def _old_business_dir(user: dict) -> Path:
    """The leftover pre-removal folder, built from the literal path."""
    folder = user_path(user["name"]) / "Business"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def test_get_file_resolves_in_the_users_folder(carol):
    chats = user_path(carol["name"]) / "Chats"
    chats.mkdir(parents=True, exist_ok=True)
    write_markdown(chats / "convo.md", "# Chat\n\n**You**: hi\n")

    result = brain.get_file("Chats/convo.md", carol)

    assert result["content"] == "# Chat\n\n**You**: hi\n"


def test_save_file_writes_into_the_users_folder(carol):
    chats = user_path(carol["name"]) / "Chats"
    chats.mkdir(parents=True, exist_ok=True)
    write_markdown(chats / "convo.md", "original")

    brain.save_file("Chats/convo.md", brain.SaveRequest(content="updated"), carol)

    assert (chats / "convo.md").read_text() == "updated"


def test_business_folder_never_leaks_into_a_listing(carol):
    write_markdown(user_path(carol["name"]) / "Personal_Only.md", "personal")
    write_markdown(_old_business_dir(carol) / "Business_Only.md", "business")

    listing = brain.list_files(carol)

    assert {f["name"] for f in listing} == {"Personal_Only.md"}


def test_old_business_files_cannot_be_reached_by_path(carol):
    write_markdown(_old_business_dir(carol) / "secret.md", "business-only content")

    with pytest.raises(HTTPException) as exc:
        brain.get_file("Business/secret.md", carol)
    assert exc.value.status_code == 403


def test_old_business_files_cannot_be_overwritten_by_path(carol):
    target = _old_business_dir(carol) / "secret.md"
    write_markdown(target, "original")

    with pytest.raises(HTTPException) as exc:
        brain.save_file("Business/secret.md", brain.SaveRequest(content="changed"), carol)
    assert exc.value.status_code == 403
    assert target.read_text() == "original"
