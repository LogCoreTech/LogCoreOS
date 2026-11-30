"""Contact blocks — Contacts List.
Reuses contacts_service.find_contact — the SAME gate the Contacts router uses.

The fourth contact-adjacent block, Custom Fields, does NOT live here — it
is registered alongside the other cross-module action blocks. It stays in core dashboard_blocks/_custom_fields.py,
ungated by module=, rather than becoming exclusively Contacts-owned by
virtue of which package file it happens to live in."""

from services import contacts_service
from services.dashboard_blocks.registry import (
    BlockRenderCtx,
    BlockRenderResult,
    BlockSpec,
    register,
)


def resolve_contacts_list(ctx: BlockRenderCtx) -> BlockRenderResult:
    """A plain list of the viewer's own visible contacts (own + pool + shared
    to them) — there was no general "list of contacts" block before this;
    Alphabetical + capped, same shape
    as the Contacts page's own default (2026-08-14) and other capped
    dashboard lists (get_top3, resolve_streaks)."""
    contacts = contacts_service.list_visible_contacts(ctx.viewer, ctx.viewer_role, ctx.is_admin)
    contacts = sorted(contacts, key=lambda c: (c.get("name") or "").lower())[:10]
    return BlockRenderResult(
        ok=True,
        data={
            "contacts": [
                {"id": c["id"], "name": c.get("name"), "type": c.get("type")} for c in contacts
            ]
        },
    )


register(
    BlockSpec(
        type="contacts_list",
        label="Contacts List",
        category="live_aggregate",
        resolver=resolve_contacts_list,
        module="contacts",
    )
)
