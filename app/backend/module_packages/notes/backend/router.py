"""Notes module — markdown notes with folders; each note is Mine or Family.

Reads/writes route through notes_service's access resolution, so family
notes in other people's folders are reachable server-side; the frontend
never decides access. A family note that isn't yours: Parents may change it,
everyone else reads it. Only its author can change who sees it."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from routers.auth import require_module
from services import family_scope, notes_service
from services.rate_limiter import rate_limit

_require_notes = require_module("notes")
_read_limit = rate_limit(60, 60)
_write_limit = rate_limit(30, 60)

router = APIRouter()

_MAX_CONTENT = 512_000


class NoteCreate(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    content: str = Field(default="", max_length=_MAX_CONTENT)
    # Mine ("private", default) or Family. `pool: true` is the older spelling
    # of scope "family" and is still accepted.
    scope: Literal["private", "family"] = "private"
    pool: bool = False


class NoteUpdate(BaseModel):
    content: str = Field(..., max_length=_MAX_CONTENT)


class FolderCreate(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    pool: bool = False


class MoveItem(BaseModel):
    from_path: str = Field(..., min_length=1, max_length=500)
    to_path: str = Field(..., min_length=1, max_length=500)
    type: str = Field(..., pattern="^(note|folder)$")


class ScopeRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    scope: Literal["private", "family"]


class ArchiveRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    archived: bool = True


class TagsRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    tags: list[str] = Field(default=[])


def _resolve(current_user: dict, path: str, need: str):
    """Return the store_user for a path the viewer can reach at >= `need`
    access (read|contribute|edit), or 404/403."""
    try:
        found = notes_service.find_note_store(
            current_user["name"],
            current_user.get("feature_role", "member"),
            current_user.get("role") == "admin",
            path,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not found:
        raise HTTPException(status_code=404, detail="Note not found")
    store_user, access = found
    if not notes_service.meets(access, need):
        raise HTTPException(status_code=403, detail="You don't have access to change this note.")
    return store_user


@router.get("")
def list_notes(
    current_user: dict = Depends(_require_notes),
    include_archived: bool = False,
):
    return notes_service.list_visible_notes(
        current_user["name"],
        current_user.get("feature_role", "member"),
        current_user.get("role") == "admin",
        include_archived=include_archived,
    )


@router.get("/file/{path:path}")
def get_note(path: str, current_user: dict = Depends(_require_notes)):
    store_user = _resolve(current_user, path, "read")
    try:
        note = notes_service.get_note(store_user, path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    pool = notes_service.is_pool(store_user)
    return {
        **note,
        "scope": notes_service.note_scope(store_user, path),
        "owner": "" if pool else store_user,
    }


@router.post("/file", status_code=201)
def create_note(
    req: NoteCreate,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    # A new note always lands in its author's own notes; Family is a flag on
    # it, not a different place.
    store_user = current_user["name"]
    scope = "family" if req.pool else req.scope
    family_scope.require_can_add(current_user, scope)
    try:
        note = notes_service.create_note(store_user, req.path, req.content)
        if scope == "family":
            notes_service.set_scope(store_user, req.path, "family")
    except ValueError as e:
        status = 409 if "already exists" in str(e) else 400
        raise HTTPException(status_code=status, detail=str(e))
    return {**note, "scope": scope, "owner": store_user}


@router.put("/file/{path:path}")
def update_note(
    path: str,
    req: NoteUpdate,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    store_user = _resolve(current_user, path, "contribute")
    try:
        result = notes_service.update_note(store_user, path, req.content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not result:
        raise HTTPException(status_code=404, detail="Note not found")
    return result


@router.delete("/file/{path:path}")
def delete_note(
    path: str,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    store_user = _resolve(current_user, path, "edit")
    try:
        deleted = notes_service.delete_note(store_user, path, deleted_by=current_user["name"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not deleted:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"ok": True}


@router.post("/folder", status_code=201)
def create_folder(
    req: FolderCreate,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    # Folders are plain containers in the author's own notes; what is Mine or
    # Family is each note (the old `pool` flag is accepted and ignored).
    store_user = current_user["name"]
    try:
        return notes_service.create_folder(store_user, req.path)
    except ValueError as e:
        status = 409 if "already exists" in str(e) else 400
        raise HTTPException(status_code=status, detail=str(e))


@router.delete("/folder/{path:path}")
def delete_folder(
    path: str,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    store_user = _resolve(current_user, path, "edit")
    try:
        notes_service.delete_folder(store_user, path, deleted_by=current_user["name"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True}


class BulkDeleteItem(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    type: str = Field(..., pattern="^(note|folder)$")


class BulkDeleteRequest(BaseModel):
    items: list[BulkDeleteItem]


@router.post("/bulk-delete")
def bulk_delete_notes(
    req: BulkDeleteRequest,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    """UX Polish Batch #4 — selecting a folder does not implicitly select its
    descendants (no tri-state tree UI), so a selected item nested under
    another selected folder is dropped before processing here (defense in
    depth — the frontend already does this dedup too) — delete_folder()
    already cascades server-side, and attempting a redundant delete on an
    already-gone child would just report a confusing spurious failure.
    Per-item access mirrors _resolve() above exactly, just reporting a
    failure instead of aborting the whole batch."""
    folder_paths = {item.path for item in req.items if item.type == "folder"}

    def _is_nested(path: str) -> bool:
        return any(path != fp and path.startswith(f"{fp}/") for fp in folder_paths)

    survivors = [item for item in req.items if not _is_nested(item.path)]

    deleted: list[str] = []
    failed: list[dict] = []
    for item in survivors:
        try:
            found = notes_service.find_note_store(
                current_user["name"],
                current_user.get("feature_role", "member"),
                current_user.get("role") == "admin",
                item.path,
            )
            if not found:
                failed.append({"path": item.path, "error": "Not found"})
                continue
            store_user, access = found
            if not notes_service.meets(access, "edit"):
                failed.append(
                    {"path": item.path, "error": "You don't have access to change this note."}
                )
                continue
            if item.type == "folder":
                ok = notes_service.delete_folder(
                    store_user, item.path, deleted_by=current_user["name"]
                )
            else:
                ok = notes_service.delete_note(
                    store_user, item.path, deleted_by=current_user["name"]
                )
            if ok:
                deleted.append(item.path)
            else:
                failed.append({"path": item.path, "error": "Not found"})
        except ValueError as exc:
            failed.append({"path": item.path, "error": str(exc)})
    return {"deleted": deleted, "failed": failed}


@router.post("/move")
def move_item(
    req: MoveItem,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    # Move is same-store, edit-level; both endpoints resolve to the same store.
    store_user = _resolve(current_user, req.from_path, "edit")
    try:
        return notes_service.move_item(store_user, req.from_path, req.to_path, req.type)
    except ValueError as e:
        status = (
            409 if "already exists" in str(e) else 404 if "not found" in str(e).lower() else 400
        )
        raise HTTPException(status_code=status, detail=str(e))


@router.post("/archive")
def set_archived(
    req: ArchiveRequest,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    store_user = _resolve(current_user, req.path, "edit")
    notes_service.set_archived(store_user, req.path, req.archived)
    return {"ok": True}


@router.put("/tags")
def set_note_tags(
    req: TagsRequest,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    """Purely organizational, same access bar as content edits (contribute,
    not edit) — tagging a shared note is closer to editing its content than
    to the structural edit-level actions (move/delete/reshare) below."""
    store_user = _resolve(current_user, req.path, "contribute")
    tags = notes_service.set_note_tags(store_user, req.path, req.tags)
    return {"tags": tags}


# ── Mine or Family ─────────────────────────────────────────────────────────────


@router.put("/scope")
def set_scope(
    req: ScopeRequest,
    current_user: dict = Depends(_require_notes),
    _rl: None = Depends(_write_limit),
):
    """Make a note (or every note in a folder) Mine or Family. Only the
    person whose note it is can do that, either way; notes in the family
    folder are always the family's."""
    store_user = _resolve(current_user, req.path, "edit")
    if store_user != current_user["name"]:
        raise HTTPException(
            status_code=403, detail="Only the person whose note this is can change who sees it."
        )
    family_scope.require_can_add(current_user, req.scope)
    try:
        changed = notes_service.set_scope(store_user, req.path, req.scope)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "changed": changed, "scope": req.scope}
