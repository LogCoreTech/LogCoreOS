"""CRUD for Notes/ files and folders in the user's Brain.

Notes stay portable plain-.md files in their author's own Notes folder. What
a file can't say about itself (tags, archived, Mine or Family, a stable id)
is on its row in the documents index (services/store/documents.py). Notes in
the family store (USERS/_household/Notes/, from before notes could be
shared one by one) are always family notes.
"""

import re
import shutil
from datetime import datetime
from pathlib import Path

from services import documents_service
from services.file_service import read_markdown, user_path, write_markdown
from services.store import documents

_SEGMENT_RE = re.compile(r"^[\w \-. ]+$")
_MAX_CONTENT_BYTES = 512_000

POOL_HOUSEHOLD = "_household"
ACCESS_LEVELS = {"read", "contribute", "edit"}
ACCESS_ORDER = {"read": 0, "contribute": 1, "edit": 2}


def meets(access: str | None, need: str) -> bool:
    """True if `access` (read|contribute|edit, or None for no access) is at
    least as strong as `need`. The single ordinal comparison every caller that
    gates a note operation by access level should use, rather than each
    re-deriving its own copy of the read < contribute < edit ordering."""
    return ACCESS_ORDER.get(access, -1) >= ACCESS_ORDER[need]


def is_pool(store_user: str) -> bool:
    return store_user == POOL_HOUSEHOLD


def pool_for() -> str:
    return POOL_HOUSEHOLD


_GETTING_STARTED_PATH = "Getting Started"
_GETTING_STARTED_CONTENT = """# Welcome to Notes

Your notes are listed newest first, with when each one changed and its first line.

## Getting around

- **New note**: creates a note (inside the folder you have picked, or at the top level on "All")
- **Folders**: the pills above the list; tap one to see just that folder
- **⋯** (next to New note): New folder, Select, Show archived and Trash
- Open a note and use its **⋯** to rename, move, archive, share with family or delete it

## Tips

- Notes auto-save as you type — no save button needed
- Your notes are stored as plain Markdown files in your Brain folder
- You can access and edit them from any AI tool that reads your Brain
"""


def _validate_path(path: str) -> None:
    parts = path.split("/")
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise ValueError("Invalid path")
    if not all(_SEGMENT_RE.match(p) for p in parts):
        raise ValueError(
            "Path contains invalid characters (use letters, digits, spaces, hyphens, dots, underscores)"
        )


_PREVIEW_CHARS = 140
_PREVIEW_READ_CHARS = 4096
_MD_LINE_PREFIX_RE = re.compile(r"^(#{1,6}\s+|[-*+]\s+(\[[ xX]\]\s+)?|\d+[.)]\s+|>\s*)")


def preview_of(text: str, name: str = "") -> str:
    """The first line of a note in plain words, for the notes list (Apple
    Notes style: title, when it changed, first line). Front matter, blank
    lines, code fences and a first heading that only repeats the note's name
    are skipped; markdown marks at the start of the line and ** / ` are
    dropped. At most _PREVIEW_CHARS characters, with … when cut."""
    _, body = documents_service.parse_front_matter(text or "")
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("```") or set(line) <= {"-", "*", "_", "="}:
            continue
        line = _MD_LINE_PREFIX_RE.sub("", line)
        line = line.replace("**", "").replace("__", "").replace("`", "").strip()
        if not line or (name and line.lower() == name.strip().lower()):
            continue
        if len(line) > _PREVIEW_CHARS:
            return line[: _PREVIEW_CHARS - 1].rstrip() + "…"
        return line
    return ""


def _preview_from_file(p: Path, name: str) -> str:
    """preview_of() for a note file, reading only its first few KB."""
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            return preview_of(fh.read(_PREVIEW_READ_CHARS), name)
    except OSError:
        return ""


def _notes_root(user_name: str) -> Path:
    return user_path(user_name) / "Notes"


def _note_path(user_name: str, path: str) -> Path:
    return _notes_root(user_name) / f"{path}.md"


def _folder_path(user_name: str, path: str) -> Path:
    return _notes_root(user_name) / path


_KINDS = ("note", "folder")


def _kind_of(user_name: str, path: str) -> str:
    """ "note" when a note file is at this path, else "folder" (tags and
    archiving apply to both)."""
    return "note" if _note_path(user_name, path).exists() else "folder"


def list_notes(
    user_name: str,
    create_default: bool = True,
    include_archived: bool = False,
) -> list[dict]:
    """Return a flat list of all notes and folders (recursive) for tree-building.
    A note also carries `modified_at` and `preview` (its first line, see
    preview_of). Every item carries `archived` (bool); by default archived items are omitted
    from the list (pass `include_archived=True` to include them too).

    `create_default=False` for pool/foreign stores so we never write a Getting
    Started note into someone else's or a pool store."""
    root = _notes_root(user_name)
    if not root.exists():
        return []
    items: list[dict] = []

    def _walk(dir_path: Path, rel: str) -> None:
        try:
            entries = sorted(dir_path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except PermissionError:
            return
        for p in entries:
            p_rel = f"{rel}/{p.name}" if rel else p.name
            if p.is_dir():
                items.append({"type": "folder", "path": p_rel, "name": p.name})
                _walk(p, p_rel)
            elif p.is_file() and p.suffix == ".md":
                note_rel = f"{rel}/{p.stem}" if rel else p.stem
                items.append(
                    {
                        "type": "note",
                        "path": note_rel,
                        "name": p.stem,
                        "modified_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
                        "preview": _preview_from_file(p, p.stem),
                    }
                )

    _walk(root, "")

    # Create a Getting Started note for first-time users (no notes exist yet)
    if create_default and not any(i["type"] == "note" for i in items):
        p = _note_path(user_name, _GETTING_STARTED_PATH)
        p.parent.mkdir(parents=True, exist_ok=True)
        write_markdown(p, _GETTING_STARTED_CONTENT)
        documents_service.index_note(user_name, _GETTING_STARTED_PATH, _GETTING_STARTED_CONTENT, p)
        items.append(
            {
                "type": "note",
                "path": _GETTING_STARTED_PATH,
                "name": "Getting Started",
                "modified_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
                "preview": preview_of(_GETTING_STARTED_CONTENT, "Getting Started"),
            }
        )

    archived_paths = set(load_archived(user_name))
    note_tags = load_note_tags(user_name)
    for item in items:
        item["archived"] = _is_archived_path(archived_paths, item["path"])
        item["tags"] = note_tags.get(item["path"], [])
    if not include_archived:
        items = [i for i in items if not i["archived"]]

    return items


def get_note(user_name: str, path: str) -> dict | None:
    _validate_path(path)
    p = _note_path(user_name, path)
    if not p.exists():
        return None
    return {
        "path": path,
        "name": Path(path).name,
        "content": read_markdown(p),
        "modified_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
        "tags": get_note_tags(user_name, path),
    }


def create_note(user_name: str, path: str, content: str = "") -> dict:
    _validate_path(path)
    if len(content.encode()) > _MAX_CONTENT_BYTES:
        raise ValueError("Content exceeds 500 KB limit")
    p = _note_path(user_name, path)
    if p.exists():
        raise ValueError(f"A note already exists at {path!r}")
    write_markdown(p, content)
    documents_service.index_note(user_name, path, content, p)
    return {
        "path": path,
        "name": Path(path).name,
        "content": content,
        "modified_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
    }


def update_note(user_name: str, path: str, content: str) -> dict | None:
    _validate_path(path)
    if len(content.encode()) > _MAX_CONTENT_BYTES:
        raise ValueError("Content exceeds 500 KB limit")
    p = _note_path(user_name, path)
    if not p.exists():
        return None
    write_markdown(p, content)
    documents_service.index_note(user_name, path, content, p)
    return {
        "path": path,
        "name": Path(path).name,
        "content": content,
        "modified_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
    }


def delete_note(user_name: str, path: str, deleted_by: str = "") -> bool:
    _validate_path(path)
    p = _note_path(user_name, path)
    if not p.exists():
        return False

    from module_packages.notes.backend import trash_handlers
    from services import trash_service

    tags = get_note_tags(user_name, path)
    title, subtitle = trash_handlers.describe("note", {"path": path})
    trash_service.soft_delete(
        store_user=user_name,
        module="notes",
        record_type="note",
        original_id=path,
        payload=None,
        deleted_by=deleted_by,
        title=title,
        subtitle=subtitle,
        original_location={"tags": {path: tags} if tags else {}},
        move_path=p,
    )
    documents.remove("note", user_name, path)
    return True


def create_folder(user_name: str, path: str) -> dict:
    _validate_path(path)
    p = _folder_path(user_name, path)
    if p.exists():
        raise ValueError(f"A folder already exists at {path!r}")
    p.mkdir(parents=True)
    return {"type": "folder", "path": path, "name": Path(path).name}


def delete_folder(user_name: str, path: str, deleted_by: str = "") -> bool:
    _validate_path(path)
    p = _folder_path(user_name, path)
    if not p.exists() or not p.is_dir():
        return False

    from module_packages.notes.backend import trash_handlers
    from services import trash_service

    all_tags = load_note_tags(user_name)
    nested_tags = {k: v for k, v in all_tags.items() if k == path or k.startswith(f"{path}/")}
    title, subtitle = trash_handlers.describe("folder", {"path": path})
    trash_service.soft_delete(
        store_user=user_name,
        module="notes",
        record_type="folder",
        original_id=path,
        payload=None,
        deleted_by=deleted_by,
        title=title,
        subtitle=subtitle,
        original_location={"tags": nested_tags},
        move_path=p,
    )
    documents.remove_tree(user_name, path, _KINDS)
    return True


def move_item(user_name: str, from_path: str, to_path: str, item_type: str) -> dict:
    """Rename or move a note or folder."""
    _validate_path(from_path)
    _validate_path(to_path)
    root = _notes_root(user_name)
    if item_type == "note":
        src = root / f"{from_path}.md"
        dst = root / f"{to_path}.md"
    else:
        src = root / from_path
        dst = root / to_path
    if not src.exists():
        raise ValueError(f"Source not found: {from_path!r}")
    if dst.exists():
        raise ValueError(f"Destination already exists: {to_path!r}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    # The index row follows the file, so the note keeps its tags, its archived
    # state and its id under the new name.
    if item_type == "note":
        documents.move("note", user_name, from_path, to_path)
    else:
        documents.move_tree(user_name, from_path, to_path, _KINDS)
    return {"from_path": from_path, "to_path": to_path, "type": item_type}


# ---------------------------------------------------------------------------
# Archiving (sidecar list keyed by path — a folder archive cascades to its
# subtree, same ancestor-walk cascade rule as sharing's _entry_for_path)
# ---------------------------------------------------------------------------


def load_archived(store_user: str) -> list[str]:
    """Paths (notes and folders) archived in this store."""
    return sorted(r["path"] for r in documents.rows(store_user, _KINDS) if r["archived"])


def _is_archived_path(archived_paths: set[str], path: str) -> bool:
    """True if `path` itself, or any ancestor folder, is archived — a folder
    archive cascades to everything inside it, same as a folder share does."""
    candidate = path
    while True:
        if candidate in archived_paths:
            return True
        if "/" not in candidate:
            return False
        candidate = candidate.rsplit("/", 1)[0]


def set_archived(store_user: str, path: str, archived: bool) -> None:
    _validate_path(path)
    documents.set_archived(_kind_of(store_user, path), store_user, path, archived)


# ---------------------------------------------------------------------------
# Sharing (sidecar index keyed by path; folder shares cascade to the subtree)
# ---------------------------------------------------------------------------


def load_note_tags(store_user: str) -> dict[str, list[str]]:
    """Path -> tags, for every tagged note/folder in this store (kept on the
    document's index row, so they follow a rename or a move)."""
    return {r["path"]: r["tags"] for r in documents.rows(store_user, _KINDS) if r["tags"]}


def get_note_tags(store_user: str, path: str) -> list[str]:
    row = documents.get(_kind_of(store_user, path), store_user, path)
    return row["tags"] if row else []


def set_note_tags(store_user: str, path: str, tags: list[str]) -> list[str]:
    _validate_path(path)
    clean = [t.strip() for t in (tags or []) if isinstance(t, str) and t.strip()]
    documents.set_tags(_kind_of(store_user, path), store_user, path, clean)
    if clean:
        from services.tags_service import register_tags

        register_tags(store_user, clean)
    return clean


def _is_parent(role: str | None, is_admin: bool) -> bool:
    from services.features_service import normalize_role

    return is_admin or normalize_role(role) == "member"


def _family_paths(store_user: str) -> set[str] | None:
    """Paths of the family notes in a store; None means "all of them" (the
    family store itself)."""
    if is_pool(store_user):
        return None
    return {r["path"] for r in documents.rows(store_user, ("note",)) if r["scope"] == "family"}


def note_scope(store_user: str, path: str) -> str:
    """ "family" or "private" for a note. A folder counts as family when
    anything inside it is."""
    family = _family_paths(store_user)
    if family is None:
        return "family"
    if path in family or any(p.startswith(f"{path}/") for p in family):
        return "family"
    return "private"


def set_scope(store_user: str, path: str, scope: str) -> int:
    """Make a note, or every note in a folder, Mine ("private") or Family.
    Returns how many notes changed."""
    _validate_path(path)
    if scope not in ("private", "family"):
        raise ValueError("scope must be 'private' or 'family'")
    if is_pool(store_user):
        if scope == "private":
            raise ValueError("Notes in the family folder belong to the family")
        return 0
    if _note_path(store_user, path).exists():
        # Make sure the file is indexed before its row is changed.
        documents_service.index_note(
            store_user,
            path,
            read_markdown(_note_path(store_user, path)),
            _note_path(store_user, path),
        )
        return documents.set_scope("note", store_user, path, scope)
    if _folder_path(store_user, path).is_dir():
        documents_service.reconcile_store(store_user)
        return documents.set_scope_tree(store_user, path, scope, ("note",))
    raise ValueError(f"Not found: {path!r}")


def resolve_access(
    viewer: str, role: str, is_admin: bool, store_user: str, path: str
) -> str | None:
    """What `viewer` may do with a note or folder in `store_user`'s folder:
    "edit", "read", or None (can't see it)."""
    if store_user == viewer:
        return "edit"
    if note_scope(store_user, path) != "family":
        return None
    return "edit" if _is_parent(role, is_admin) else "read"


def _annotate(item: dict, store_user: str, viewer: str, access: str, scope: str) -> dict:
    out = dict(item)
    if store_user == POOL_HOUSEHOLD:
        out["_owner"] = "household"
    elif store_user != viewer:
        out["_owner"] = store_user
    out["_access"] = access
    out["scope"] = scope
    out["owner"] = "" if store_user == POOL_HOUSEHOLD else store_user
    return out


def store_for_owner(owner: str | None, viewer: str) -> str:
    if owner == "household":
        return POOL_HOUSEHOLD
    return owner or viewer


def _other_stores(viewer: str) -> list[str]:
    """Every folder besides the viewer's own that can hold family notes: the
    family store first, then everyone else's."""
    from services import auth_service

    return [pool_for()] + [u["name"] for u in auth_service.list_users() if u["name"] != viewer]


def list_visible_notes(
    viewer: str, role: str, is_admin: bool, include_archived: bool = False
) -> list[dict]:
    """The viewer's own notes plus every family note, each with `scope`,
    `owner`, `_access` and (for someone else's) `_owner`. A folder from
    another person's notes is listed only when it holds a family note.
    Archived items are omitted by default, per store, same as list_notes."""
    own_family = _family_paths(viewer) or set()
    results = []
    for item in list_notes(viewer, create_default=True, include_archived=include_archived):
        is_family = item["path"] in own_family or any(
            p.startswith(f"{item['path']}/") for p in own_family
        )
        results.append({**item, "_access": "edit", "scope": "family" if is_family else "private"})
        results[-1]["owner"] = viewer
    access = "edit" if _is_parent(role, is_admin) else "read"
    for store_user in _other_stores(viewer):
        family = _family_paths(store_user)
        for item in list_notes(store_user, create_default=False, include_archived=include_archived):
            path = item["path"]
            if family is not None:
                if item["type"] == "note" and path not in family:
                    continue
                if item["type"] == "folder" and not any(p.startswith(f"{path}/") for p in family):
                    continue
            results.append(_annotate(item, store_user, viewer, access, "family"))
    return results


def find_note_store(viewer: str, role: str, is_admin: bool, path: str, owner: str | None = None):
    """Locate the store + access for a note/folder path the viewer can reach.
    Returns (store_user, access) or None. Checks the viewer's own notes, the
    family store, then everyone else's family notes, in that order; first
    match wins. Pass `owner` (a note's `_owner` field, as returned by
    list_visible_notes) to look in that one store only when the same path
    could exist in more than one."""
    _validate_path(path)  # reject traversal before touching the filesystem

    def _exists(store_user: str) -> bool:
        return _note_path(store_user, path).exists() or _folder_path(store_user, path).exists()

    if owner is not None:
        store_user = store_for_owner(owner, viewer)
        if not _exists(store_user):
            return None
        access = resolve_access(viewer, role, is_admin, store_user, path)
        return (store_user, access) if access else None
    if _exists(viewer):
        return (viewer, "edit")
    for store_user in _other_stores(viewer):
        if not _exists(store_user):
            continue
        access = resolve_access(viewer, role, is_admin, store_user, path)
        if access:
            return (store_user, access)
    return None


def transfer_ownership(
    store_user: str, path: str, item_type: str, *, new_owner: str, by: str = ""
) -> None:
    """Move a note or folder into another person's notes, or into the family
    store (new_owner = the pool). The files move; their index rows (ids, tags,
    archived) go with them and take the new store's default scope: family in
    the family store, private in a person's."""
    _validate_path(path)
    src_root = _notes_root(store_user)
    dst_root = _notes_root(new_owner)
    if item_type == "note":
        src = src_root / f"{path}.md"
        dst = dst_root / f"{path}.md"
    else:
        src = src_root / path
        dst = dst_root / path
    if not src.exists():
        raise ValueError(f"Source not found: {path!r}")
    if dst.exists():
        raise ValueError(f"Destination already exists: {path!r}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    documents.change_store(store_user, new_owner, path, _KINDS)


def keep_family_notes(user_name: str) -> int:
    """Before an account is deleted: move the family notes in that person's
    folder to the family store, so what they shared stays with the family.
    A note whose path is already taken there gets " - <name>" added.
    Returns how many notes moved."""
    moved = 0
    for path in sorted(_family_paths(user_name) or ()):
        if not _note_path(user_name, path).exists():
            continue
        target = path
        if _note_path(pool_for(), target).exists():
            target = f"{path} - {user_name}"
        if target != path:
            move_item(user_name, path, target, "note")
        transfer_ownership(user_name, target, "note", new_owner=pool_for())
        moved += 1
    return moved
