"""Contacts interactions: the call/email/meeting/note timeline for a contact.

contribute access may log interactions but never edit core contact fields,
delete, or reshare — enforced via _require_contribute (shared with the core
router). (This file was router_deals.py until the 2026-11-15 family-only
conversion removed the deals pipeline.)"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from module_packages.contacts.backend.router import (
    _find_or_404,
    _require_contribute,
    _require_edit,
    _validate_id,
)
from routers.auth import require_module
from services import contacts_service
from services.rate_limiter import rate_limit

_require_contacts = require_module("contacts")
_read_limit = rate_limit(60, 60)
_write_limit = rate_limit(30, 60)

router = APIRouter()


class InteractionCreate(BaseModel):
    type: str = Field(default="note", pattern="^(call|email|meeting|text|note)$")
    summary: str = Field(default="", max_length=5000)
    date: str | None = None
    follow_up: str | None = None


class InteractionUpdate(BaseModel):
    summary: str | None = Field(default=None, max_length=5000)
    follow_up: str | None = None
    follow_up_done: bool | None = None


# ---------------------------------------------------------------------------
# Interactions
# ---------------------------------------------------------------------------


@router.get("/{contact_id}/interactions")
def list_interactions(
    contact_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_read_limit),
):
    store_user, contact, _access = _find_or_404(current_user, contact_id)
    return contacts_service.list_interactions(store_user, contact_id)


@router.post("/{contact_id}/interactions")
def add_interaction(
    contact_id: str,
    req: InteractionCreate,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_contribute(access)
    try:
        return contacts_service.add_interaction(
            store_user,
            contact_id,
            req.model_dump(),
            created_by=current_user["name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{contact_id}/interactions/{interaction_id}")
def update_interaction(
    contact_id: str,
    interaction_id: str,
    req: InteractionUpdate,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_contribute(access)
    updated = contacts_service.update_interaction(
        store_user,
        interaction_id,
        req.model_dump(exclude_unset=True),
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Interaction not found")
    return updated


@router.delete("/{contact_id}/interactions/{interaction_id}")
def delete_interaction(
    contact_id: str,
    interaction_id: str,
    current_user: dict = Depends(_require_contacts),
    _rl: None = Depends(_write_limit),
):
    store_user, _contact, access = _find_or_404(current_user, contact_id)
    _require_edit(access)
    if not contacts_service.delete_interaction(store_user, interaction_id):
        raise HTTPException(status_code=404, detail="Interaction not found")
    return {"ok": True}
