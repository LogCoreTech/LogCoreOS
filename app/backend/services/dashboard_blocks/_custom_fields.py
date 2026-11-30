"""Custom Fields block — shows one contact's custom field values. (It also
read Asset fields until the Assets module was removed, 2026-11-30.)"""

from services import contacts_service
from services.dashboard_blocks.registry import (
    BlockRenderCtx,
    BlockRenderResult,
    BlockSpec,
    register,
)


def resolve_custom_fields(ctx: BlockRenderCtx) -> BlockRenderResult:
    contact_id = ctx.config.get("contact_id")
    if contact_id:
        found = contacts_service.find_contact(ctx.viewer, ctx.viewer_role, ctx.is_admin, contact_id)
        if found is None:
            return BlockRenderResult(ok=False, locked_reason="no_access")
        _store_user, contact, _access = found
        return BlockRenderResult(
            ok=True, data={"fields": contact.get("custom", {}), "name": contact.get("name")}
        )
    return BlockRenderResult(ok=False, locked_reason="not_found")


register(
    BlockSpec(
        type="custom_fields",
        label="Custom Fields",
        category="record_linked",
        resolver=resolve_custom_fields,
        record_ref_fields={"contact_id": "contacts"},
        module="contacts",
    )
)
