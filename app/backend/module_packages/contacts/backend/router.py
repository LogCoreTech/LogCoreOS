"""Contacts (CRM) module — core: contact CRUD, self-contact/profile,
read-only custom field definitions, CSV import/export, per-contact photo, and the
cross-module finance summary. Interactions live in router_interactions.py,
access/sharing (including the member/role pickers) in router_sharing.py, and
the write-focused n8n automation API in router_automation.py —
module_packages/contacts/manifest.py's `_get_router()` composes all four into
one router, mirroring module_packages/finance/backend/router.py's own split
exactly.

Access is resolved server-side via contacts_service.find_contact(); the
frontend never decides it. contribute = log interactions
only (never edit core fields / delete / reshare) — enforced here and in
router_interactions.py.
"""

import csv
import io
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from routers.auth import get_current_user, require_admin, require_module
from services import auth_service, contacts_service
from services.file_service import contact_photo_path
from services.rate_limiter import rate_limit

_ALLOWED_PHOTO_TYPES: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/avif": "avif",
}
_PHOTO_MAX_BYTES = 5 * 1024 * 1024  # 5 MB

_require_contacts = require_module("contacts")
_read_limit = rate_limit(60, 60)
_write_limit = rate_limit(30, 60)

router = APIRouter()


def _validate_id(value: str, label: str = "ID") -> str:
    try:
        UUID(value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid {label} format")
    return value


def _find_or_404(user: dict, contact_id: str):
    _validate_id(contact_id, "contact ID")
    found = contacts_service.find_contact(
        user["name"],
        user.get("feature_role", "member"),
        user.get("role") == "admin",
        contact_id,
    )
    if not found:
        raise HTTPException(status_code=404, detail="Contact not found")
    return found  # (store_user, contact, access)


def _require_edit(access: str) -> None:
    if access != "edit":
        raise HTTPException(status_code=403, detail="You don't have edit access to this contact.")


def _require_contribute(access: str) -> None:
    if access not in ("edit", "contribute"):
        raise HTTPException(status_code=403, detail="You can't add to this contact.")


# Profile fields merged in from the retired Profile module. "Basic" fields are
# just like any other Contact field (shareable); private ones are stripped for
# any non-owner viewer at the service layer regardless of what's set here.
# employer/industry/education/years_experience/skills now live inside
# career_history entries, not as flat fields — see contacts_service.py.
_PROFILE_BASIC_FIELDS = [
    "pronouns",
    "city",
    "state",
    "country",
    "occupation",
    "gender",
    "marital_status",
    "pets",
    "life_mission",
    "core_values",
    "key_constraints",
]
_PROFILE_PRIVATE_FIELDS = [
    "wake_weekday",
    "wake_weekend",
    "bedtime",
    "work_start",
    "work_end",
    "height_cm",
    "height_unit",
    "weight_kg",
    "weight_unit",
    "blood_type",
    "conditions",
    "medications",
    "diet",
    "exercise",
    "income_range",
    "budget_style",
    "communication_style",
    "tone",
    "response_language",
    "topics_to_emphasize",
    "topics_to_avoid",
]


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class ContactCreate(BaseModel):
    type: str = Field(default="person", pattern="^(person|company)$")
    name: str = Field(..., min_length=1, max_length=200)
    emails: list[str] | None = None
    phones: list[dict] | None = None
    address: str | None = None
    company_id: str | None = None
    tags: list[str] | None = None
    birthday: str | None = None
    status: str | None = None
    notes: str | None = None
    custom: dict | None = None
    # Defaults True (2026-08-17) — a new contact is visible to the whole
    # household pool by default; "make personal" (pool=false) is the
    # explicit opt-out, not the other way around. No longer admin-gated —
    # any contacts-module user may create directly in the household pool.
    pool: bool = True
    # Profile-merge fields — basic (shareable)
    pronouns: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    occupation: str | None = None
    gender: str | None = None
    marital_status: str | None = None
    pets: str | None = None
    life_mission: str | None = None
    core_values: list[str] | None = Field(default=None, max_length=30)
    key_constraints: str | None = None
    priority_order: list[str] | dict | None = None
    career_history: list[dict] | None = None
    locations: list[dict] | None = None
    hours: list[dict] | None = None
    # Profile-merge fields — private (never leave the owner's own view)
    wake_weekday: str | None = None
    wake_weekend: str | None = None
    bedtime: str | None = None
    work_start: str | None = None
    work_end: str | None = None
    height_cm: float | None = None
    height_unit: str | None = None
    weight_kg: float | None = None
    weight_unit: str | None = None
    blood_type: str | None = None
    conditions: str | None = None
    medications: str | None = None
    diet: str | None = None
    exercise: str | None = None
    income_range: str | None = None
    budget_style: str | None = None
    communication_style: str | None = None
    tone: str | None = None
    response_language: str | None = None
    topics_to_emphasize: str | None = None
    topics_to_avoid: str | None = None


class ContactUpdate(BaseModel):
    type: str | None = Field(default=None, pattern="^(person|company)$")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    emails: list[str] | None = None
    phones: list[dict] | None = None
    address: str | None = None
    company_id: str | None = None
    tags: list[str] | None = None
    birthday: str | None = None
    status: str | None = None
    notes: str | None = None
    custom: dict | None = None
    pronouns: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    occupation: str | None = None
    gender: str | None = None
    marital_status: str | None = None
    pets: str | None = None
    life_mission: str | None = None
    core_values: list[str] | None = Field(default=None, max_length=30)
    key_constraints: str | None = None
    priority_order: list[str] | dict | None = None
    career_history: list[dict] | None = None
    locations: list[dict] | None = None
    hours: list[dict] | None = None
    # Self-contact-only, owner-toggleable (2026-08-18) — enforcement (only
    # the owner can ever change this) lives in contacts_service.update_contact,
    # not here; the router has no special-case gate for it.
    hidden_sections: list[str] | None = Field(default=None, max_length=6)
    wake_weekday: str | None = None
    wake_weekend: str | None = None
    bedtime: str | None = None
    work_start: str | None = None
    work_end: str | None = None
    height_cm: float | None = None
    height_unit: str | None = None
    weight_kg: float | None = None
    weight_unit: str | None = None
    blood_type: str | None = None
    conditions: str | None = None
    medications: str | None = None
    diet: str | None = None
    exercise: str | None = None
    income_range: str | None = None
    budget_style: str | None = None
    communication_style: str | None = None
    tone: str | None = None
    response_language: str | None = None
    topics_to_emphasize: str | None = None
    topics_to_avoid: str | None = None


class BulkConvertRequest(BaseModel):
    contact_ids: list[str] | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------------------
# Contacts CRUD
# ---------------------------------------------------------------------------


@router.get("")
def list_contacts(
    include_archived: bool = Query(default=False),
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    return contacts_service.list_visible_contacts(
        current_user["name"],
        current_user.get("feature_role", "member"),
        current_user.get("role") == "admin",
        include_archived,
    )


@router.post("")
def create_contact(
    req: ContactCreate,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user = contacts_service.pool_for() if req.pool else current_user["name"]
    data = req.model_dump(exclude={"pool"})
    try:
        contact = contacts_service.create_contact(store_user, data, created_by=current_user["name"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return contacts_service.annotate(contact, store_user, current_user["name"], "edit")


@router.post("/convert-bulk")
def convert_contacts_bulk(
    req: BulkConvertRequest,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    """Convert some or all of the caller's own personal contacts into the
    household pool in one call (owner ask, 2026-08-17: "have so
    many" personal contacts to move). Self-service, scoped to the caller's
    own store only — every contact found there is already something they
    have edit access to (store_user == viewer), so no separate per-item
    access check is needed; `contact_ids`, if given, is intersected against
    that same own-store set, so a stray or someone-else's id is silently
    dropped rather than acted on. Omitting `contact_ids` converts every
    eligible (non-self) contact in the caller's own store."""
    store_user = current_user["name"]
    pool_target = contacts_service.pool_for()
    eligible_ids = {
        c["id"] for c in contacts_service.list_contacts(store_user) if not c.get("self_of")
    }
    targets = eligible_ids if req.contact_ids is None else (set(req.contact_ids) & eligible_ids)
    converted = 0
    for contact_id in targets:
        try:
            contacts_service.transfer_ownership(
                store_user, contact_id, new_owner=pool_target, by=current_user["name"]
            )
            converted += 1
        except ValueError:
            continue
    return {"converted": converted, "skipped": len(targets) - converted}


@router.get("/available-for-linking")
def list_contacts_available_for_linking(
    current_user: dict = Depends(require_admin),
    _rl: None = Depends(_read_limit),
):
    """Household-pool contacts with no self_of set yet — candidates for the
    "link to an existing contact" picker on the create-user form (owner item
    #4, creation-only). Admin-only, and always reads the
    household pool — account creation is a household-pool concept.
    Deliberately NOT gated on
    require_module("contacts") either, on top of that — same reasoning as
    GET/PATCH /contacts/me: self-contact linking is account-creation
    infrastructure that must keep working even if Contacts is disabled for
    the admin performing it or uninstalled instance-wide, exactly like a
    self-contact itself always resolves regardless of module state."""
    return [
        {"id": c["id"], "name": c.get("name"), "type": c.get("type")}
        for c in contacts_service.list_contacts(contacts_service.POOL_HOUSEHOLD)
        if not c.get("self_of") and not c.get("archived")
    ]


@router.get("/fields")
def get_fields(
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    return contacts_service.get_custom_fields()


@router.get("/export/csv", response_class=PlainTextResponse)
def export_csv(
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    contacts = contacts_service.list_visible_contacts(
        current_user["name"],
        current_user.get("feature_role", "member"),
        current_user.get("role") == "admin",
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["name", "type", "emails", "phones", "address", "tags", "status", "notes"])
    for c in contacts:
        writer.writerow(
            [
                c.get("name", ""),
                c.get("type", ""),
                "; ".join(c.get("emails", [])),
                "; ".join(c.get("phones", [])),
                c.get("address", ""),
                "; ".join(c.get("tags", [])),
                c.get("status", ""),
                c.get("notes", ""),
            ]
        )
    return PlainTextResponse(buf.getvalue(), media_type="text/csv")


class CsvCommit(BaseModel):
    rows: list[dict] = Field(default=[], max_length=2000)


@router.post("/import/csv")
def import_csv_preview(
    file: UploadFile = File(...),
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    raw = file.file.read(5 * 1024 * 1024)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 CSV")
    reader = csv.DictReader(io.StringIO(text))
    rows = [dict(r) for r in reader][:2000]
    return {"headers": reader.fieldnames or [], "rows": rows[:20], "total_rows": len(rows)}


@router.post("/import/csv/commit")
def import_csv_commit(
    req: CsvCommit,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    """Simple column-name import: name / email / phone / tags (dedup by name/email)."""
    store = current_user["name"]
    created, skipped = 0, 0
    for row in req.rows:
        name = (row.get("name") or row.get("Name") or "").strip()
        email = (row.get("email") or row.get("Email") or "").strip()
        if not name:
            skipped += 1
            continue
        if contacts_service.find_match(store, name=name, email=email):
            skipped += 1
            continue
        data = {"name": name, "type": "person"}
        if email:
            data["emails"] = [email]
        phone = (row.get("phone") or row.get("Phone") or "").strip()
        if phone:
            data["phones"] = [phone]
        tags = (row.get("tags") or row.get("Tags") or "").strip()
        if tags:
            data["tags"] = [t.strip() for t in tags.replace(";", ",").split(",") if t.strip()]
        try:
            contacts_service.create_contact(store, data, created_by=store)
            created += 1
        except ValueError:
            skipped += 1
    return {"created": created, "skipped": skipped}


@router.get("/me")
def get_my_contact(
    current_user: dict = Depends(get_current_user),
    _rl: None = Depends(_read_limit),
):
    """The caller's own self-contact — gated by login only, NOT the contacts
    module. Profile had no module gate before this merge (every authenticated
    user, including guests with contacts disabled by default, could use it);
    this preserves that so nobody loses their own profile because Contacts is
    disabled for them. All other contact features stay module-gated.

    Physically stored in the household pool, not the caller's own store
    (2026-08-17) — annotate() with POOL_HOUSEHOLD as store_user, not
    current_user["name"], or the response would carry the wrong _owner
    resolution (annotate()'s own self_of check still correctly omits the
    badge either way, but store_user also feeds _strip_private()'s legacy
    comparison, which self_of now covers independently — pass the true store
    for correctness, not because a real bug currently depends on it)."""
    contact = contacts_service.get_self_contact(current_user["name"], create_if_missing=True)
    return contacts_service.annotate(
        contact, contacts_service.POOL_HOUSEHOLD, current_user["name"], "edit"
    )


@router.patch("/me")
def update_my_contact(
    req: ContactUpdate,
    current_user: dict = Depends(get_current_user),
    _rl: None = Depends(_write_limit),
):
    contact = contacts_service.get_self_contact(current_user["name"], create_if_missing=True)
    try:
        updated = contacts_service.update_contact(
            contacts_service.POOL_HOUSEHOLD,
            contact["id"],
            req.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return contacts_service.annotate(
        updated, contacts_service.POOL_HOUSEHOLD, current_user["name"], "edit"
    )


@router.post("/{contact_id}/affiliations/{other_id}")
def link_affiliation(
    contact_id: str,
    other_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    try:
        updated, _other = contacts_service.link_affiliation(
            current_user["name"],
            current_user.get("feature_role", "member"),
            current_user.get("role") == "admin",
            contact_id,
            other_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return updated


@router.delete("/{contact_id}/affiliations/{other_id}")
def unlink_affiliation(
    contact_id: str,
    other_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    try:
        updated, _other = contacts_service.unlink_affiliation(
            current_user["name"],
            current_user.get("feature_role", "member"),
            current_user.get("role") == "admin",
            contact_id,
            other_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return updated


@router.get("/{contact_id}")
def get_contact(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    store_user, contact, access = _find_or_404(current_user, contact_id)
    return contacts_service.annotate(contact, store_user, current_user["name"], access)


@router.patch("/{contact_id}")
def update_contact(
    contact_id: str,
    req: ContactUpdate,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_edit(access)
    try:
        updated = contacts_service.update_contact(
            store_user,
            contact_id,
            req.model_dump(exclude_unset=True),
            viewer=current_user["name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return contacts_service.annotate(updated, store_user, current_user["name"], "edit")


@router.post("/{contact_id}/convert")
def convert_contact_to_pool(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    """Move a personal contact into the household pool — mirrors
    Assets' own convert-to-pool action, but self-service (edit access, not
    admin-only): any contacts-module user can already create a contact
    directly into the pool (2026-08-17's pool-default-sharing pass), so
    gating the "convert an existing one" path behind admin would just be
    inconsistent friction, not a real security boundary — a user can already
    get the same end state by creating a fresh pool contact with the same
    info. Self-contacts are excluded structurally, not by a special-case
    check: they already live in a pool store (POOL_HOUSEHOLD), so the
    is_pool(store_user) guard below catches them the same as any other
    already-pool contact."""
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    if contacts_service.is_pool(store_user):
        raise HTTPException(status_code=400, detail="Already a pool contact")
    _require_edit(access)
    pool_target = contacts_service.pool_for()
    try:
        moved = contacts_service.transfer_ownership(
            store_user, contact_id, new_owner=pool_target, by=current_user["name"]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    # Full annotated record, not just {"ok": True} — the frontend's onSaved()
    # convention (ContactModal.jsx) expects a real contact back, the same
    # shape update_contact/create_contact already return, so it can re-sync
    # an open detail panel in place instead of needing a separate reload.
    return contacts_service.annotate(moved, pool_target, current_user["name"], "edit")


@router.post("/{contact_id}/archive")
def archive_contact(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_edit(access)
    try:
        contacts_service.set_archived(
            store_user,
            contact_id,
            True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


@router.post("/{contact_id}/unarchive")
def unarchive_contact(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_edit(access)
    contacts_service.set_archived(
        store_user,
        contact_id,
        False,
    )
    return {"ok": True}


@router.delete("/{contact_id}")
def delete_contact(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    if contacts_service.is_pool(store_user):
        if current_user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Only admins delete pool contacts")
    else:
        _require_edit(access)
    try:
        contacts_service.delete_contact(
            store_user,
            contact_id,
            deleted_by=current_user["name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


class BulkDeleteRequest(BaseModel):
    ids: list[str]


@router.post("/bulk-delete")
def bulk_delete_contacts(
    req: BulkDeleteRequest,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    """UX Polish Batch #4 — same per-item access resolution as the
    single-item delete above (pool contacts admin-only, personal contacts
    need edit access), just never letting one item's failure abort the rest
    of the batch — a pool multi-select must not assume uniform access
    across every selected item."""
    deleted: list[str] = []
    failed: list[dict] = []
    for contact_id in req.ids:
        try:
            _validate_id(contact_id, "contact ID")
            found = contacts_service.find_contact(
                current_user["name"],
                current_user.get("feature_role", "member"),
                current_user.get("role") == "admin",
                contact_id,
            )
            if not found:
                failed.append({"id": contact_id, "error": "Contact not found"})
                continue
            store_user, contact, access = found
            if contacts_service.is_pool(store_user):
                if current_user.get("role") != "admin":
                    failed.append({"id": contact_id, "error": "Only admins delete pool contacts"})
                    continue
            elif access != "edit":
                failed.append(
                    {"id": contact_id, "error": "You don't have edit access to this contact."}
                )
                continue
            contacts_service.delete_contact(
                store_user,
                contact_id,
                deleted_by=current_user["name"],
            )
            deleted.append(contact_id)
        except HTTPException as exc:
            failed.append({"id": contact_id, "error": exc.detail})
        except ValueError as exc:
            failed.append({"id": contact_id, "error": str(exc)})
    return {"deleted": deleted, "failed": failed}


# ---------------------------------------------------------------------------
# Photo — shows at the top of the card in place of the type/gender icon
# ---------------------------------------------------------------------------


@router.post("/{contact_id}/photo")
async def upload_contact_photo(
    contact_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_edit(access)
    ext = _ALLOWED_PHOTO_TYPES.get(file.content_type or "")
    if not ext:
        raise HTTPException(
            status_code=400, detail="Only JPEG, PNG, WebP, or AVIF images are allowed"
        )
    data = await file.read()
    if len(data) > _PHOTO_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Image must be under 5 MB")
    updated = contacts_service.set_contact_photo(store_user, contact_id, ext)
    if updated is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    photo_path = contact_photo_path(store_user, contact_id, ext)
    photo_path.parent.mkdir(parents=True, exist_ok=True)
    photo_path.write_bytes(data)
    return {"ok": True}


@router.get("/{contact_id}/photo")
def get_contact_photo(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    store_user, contact, _access = _find_or_404(current_user, contact_id)
    ext = contact.get("photo_ext")
    if not ext:
        raise HTTPException(status_code=404, detail="No photo uploaded")
    path = contact_photo_path(
        store_user,
        contact_id,
        ext,
    )
    if not path.exists():
        raise HTTPException(status_code=404, detail="No photo uploaded")
    mime = {v: k for k, v in _ALLOWED_PHOTO_TYPES.items()}.get(ext, "application/octet-stream")
    return FileResponse(str(path), media_type=mime)


@router.delete("/{contact_id}/photo", status_code=204)
def delete_contact_photo(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_edit(access)
    contacts_service.clear_contact_photo(store_user, contact_id)


# ---------------------------------------------------------------------------
# Contact money view (cross-module read, scoped to the viewer's finance access)
# ---------------------------------------------------------------------------


@router.get("/{contact_id}/finance")
def contact_finance(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    """Money references for this contact — what the viewer has spent at / received
    from them as a payee — drawn ONLY from finance books the viewer can access
    (personal books stay invisible to others)."""
    _find_or_404(current_user, contact_id)
    if "finance" in (current_user.get("disabled_modules") or []):
        return {"available": False}
    from services import finance_service

    viewer = current_user["name"]
    viewer_role = current_user.get("feature_role", "member")
    is_admin = current_user.get("role") == "admin"

    spent, received, tx_count = 0, 0, 0
    try:
        books = finance_service.list_visible_books(viewer, viewer_role, is_admin)
        for b in books:
            store = finance_service.store_for_annotated(b, viewer)
            txs, _total = finance_service.list_transactions(store, b["id"])
            for t in txs:
                if t.get("payee_contact_id") == contact_id:
                    tx_count += 1
                    if t.get("amount_cents", 0) < 0:
                        spent += -t["amount_cents"]
                    else:
                        received += t["amount_cents"]
    except Exception:
        pass

    return {
        "available": True,
        "spent_cents": spent,
        "received_cents": received,
        "tx_count": tx_count,
    }
