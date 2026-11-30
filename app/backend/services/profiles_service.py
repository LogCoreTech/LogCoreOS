"""Profile pages: one markdown page per person in the address book, the
place where what the family (and the AI) knows about someone is written down.

A page lives beside the person's record: USERS/<store>/People/<contact id>.md,
where <store> is the contact's store (the family's for a family contact, the
owner's for a private one), and is indexed as a `profile` document. The file
is the source of truth; the index only makes it searchable.

Who reads and writes a page follows the contact (contacts_service.resolve_access),
with one extra rule from the family rework plan: the page of someone who has
their own account (`self_of`) is read only by that person and by Parents, so
a Kid's or a Guest's page is not open to the other children.

Dated notes follow the library's line convention: "- YYYY-MM-DD: text" under a
"## Notes" heading, newest last, so the page stays readable without the app.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from services import contacts_service, documents_service
from services.file_service import user_path, write_markdown
from services.store import documents

PEOPLE_FOLDER = "People"
NOTES_HEADING = "## Notes"
_MAX_PAGE = 200_000
_MAX_NOTE = 2_000
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


class ProfileError(Exception):
    """Raised with an HTTP status the router passes on (404 or 403)."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def page_file(store: str, contact_id: str) -> Path:
    if not _ID_RE.match(contact_id or ""):
        raise ProfileError(404, "Person not found")
    return user_path(store) / PEOPLE_FOLDER / f"{contact_id}.md"


def _is_parent(user: dict) -> bool:
    from services import family_scope

    return family_scope.is_parent(user)


def _locate(user: dict, contact_id: str) -> tuple[str, dict, str]:
    """(store, contact, access) when this person may read the page."""
    found = contacts_service.find_contact(
        user["name"], user.get("feature_role", "member"), user.get("role") == "admin", contact_id
    )
    if found is None:
        raise ProfileError(404, "Person not found")
    store, contact, access = found
    self_of = contact.get("self_of")
    if self_of and self_of != user["name"] and not _is_parent(user):
        raise ProfileError(404, "Person not found")
    return store, contact, access


def _can_write(user: dict, contact: dict, access: str) -> bool:
    if access == "edit":
        return True
    # Parents keep notes on everyone in the family, the people with accounts too.
    return _is_parent(user)


def _index(store: str, contact: dict, content: str, file: Path) -> None:
    index_profile(store, contact["id"], content, file, title=contact.get("name"))


def index_profile(
    store: str, contact_id: str, content: str, file: Path | None = None, title: str | None = None
) -> str:
    stat = file.stat() if file is not None and file.exists() else None
    return documents.index_file(
        "profile",
        store,
        contact_id,
        title=title or contact_id,
        body=content,
        size=stat.st_size if stat else len(content.encode()),
        mtime=stat.st_mtime if stat else None,
    )


def read(user: dict, contact_id: str) -> dict[str, Any]:
    store, contact, access = _locate(user, contact_id)
    file = page_file(store, contact_id)
    content = file.read_text(encoding="utf-8") if file.is_file() else ""
    return {
        "contact_id": contact_id,
        "name": contact.get("name", ""),
        "content": content,
        "can_edit": _can_write(user, contact, access),
    }


def write(user: dict, contact_id: str, content: str) -> dict[str, Any]:
    store, contact, access = _locate(user, contact_id)
    if not _can_write(user, contact, access):
        raise ProfileError(403, "You can read this page but not change it.")
    content = (content or "")[:_MAX_PAGE]
    file = page_file(store, contact_id)
    write_markdown(file, content)
    _index(store, contact, content, file)
    return read(user, contact_id)


def append_note(content: str, text: str, when: str) -> str:
    """The page with one dated line added under its Notes heading (made when missing)."""
    line = f"- {when}: {text}"
    if NOTES_HEADING not in content.splitlines():
        base = content.rstrip("\n")
        return (base + "\n\n" if base else "") + f"{NOTES_HEADING}\n\n{line}\n"
    lines = content.rstrip("\n").split("\n")
    start = lines.index(NOTES_HEADING)
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
        len(lines),
    )
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, line)
    return "\n".join(lines) + "\n"


def add_note(user: dict, contact_id: str, text: str, when: str | None = None) -> dict[str, Any]:
    text = " ".join((text or "").split())[:_MAX_NOTE]
    if not text:
        raise ValueError("The note is empty.")
    if not when:
        # The writer's own day, not the server's: a note added at 9 pm in
        # Chicago is still today there, though the server is already on tomorrow (UTC).
        from services.auth_service import today_for_user

        when = today_for_user(user["name"]).isoformat()
    date.fromisoformat(when)
    store, contact, access = _locate(user, contact_id)
    if not _can_write(user, contact, access):
        raise ProfileError(403, "You can read this page but not change it.")
    file = page_file(store, contact_id)
    content = file.read_text(encoding="utf-8") if file.is_file() else ""
    content = append_note(content, text, when)
    write_markdown(file, content)
    _index(store, contact, content, file)
    return read(user, contact_id)


def interaction_note(item: dict) -> tuple[str, str]:
    """(date, text) for one entry of the old interactions log, as a page note."""
    when = (item.get("date") or "")[:10]
    try:
        date.fromisoformat(when)
    except ValueError:
        when = (item.get("created_at") or "")[:10] or date.today().isoformat()
    kind = item.get("type") or "note"
    text = (item.get("summary") or item.get("notes") or "").strip() or "(no summary)"
    if kind != "note":
        text = f"({kind}) {text}"
    if item.get("follow_up"):
        text += f" (follow up {item['follow_up']})"
    return when, text


def add_note_in_store(store: str, contact: dict, text: str, when: str) -> None:
    """For the one-time import: a note straight into a store, no viewer check."""
    file = page_file(store, contact["id"])
    content = file.read_text(encoding="utf-8") if file.is_file() else ""
    content = append_note(content, " ".join(text.split())[:_MAX_NOTE], when)
    write_markdown(file, content)
    _index(store, contact, content, file)


def move_page(old_store: str, new_store: str, contact: dict) -> None:
    """Carry a person's page along when their record changes stores (Mine to
    Family or to someone else). A page already at the destination wins and the
    old one is kept beside it as "<id> (moved).md", so nothing is lost."""
    if old_store == new_store:
        return
    src = page_file(old_store, contact["id"])
    if not src.is_file():
        return
    content = src.read_text(encoding="utf-8")
    dest = page_file(new_store, contact["id"])
    if dest.exists():
        dest = dest.with_name(f"{contact['id']} - moved.md")
        write_markdown(dest, content)
        src.unlink()
        documents.remove("profile", old_store, contact["id"])
        return
    write_markdown(dest, content)
    src.unlink()
    documents.remove("profile", old_store, contact["id"])
    _index(new_store, contact, content, dest)


def reconcile_store(store: str, root: Path, known_rows: list[dict[str, Any]]) -> dict[str, int]:
    """Index pages edited outside the app; drop rows whose file is gone."""
    counts = {"indexed": 0, "removed": 0}
    folder = root / PEOPLE_FOLDER
    found = {}
    if folder.is_dir():
        found = {f.stem: f for f in folder.glob("*.md") if _ID_RE.match(f.stem)}
    known = {r["path"]: r for r in known_rows}
    names = {c["id"]: c.get("name") for c in contacts_service.list_contacts(store)} if found else {}
    for contact_id, file in found.items():
        stat = file.stat()
        row = known.get(contact_id)
        if row is None or row["mtime"] != stat.st_mtime or row["size"] != stat.st_size:
            index_profile(
                store,
                contact_id,
                documents_service._read(file),
                file,
                title=names.get(contact_id),
            )
            counts["indexed"] += 1
    for path in known:
        if path not in found:
            documents.remove("profile", store, path)
            counts["removed"] += 1
    return counts
