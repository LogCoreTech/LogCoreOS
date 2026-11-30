"""Mine or Family: who sees and who may change a record (stage 3 of the
family rework). Shared by every module whose records can be either.

- A PRIVATE record is seen and changed only by its owner.
- A FAMILY record is seen by everyone in the family. Its owner and any Parent
  may change or remove it. Someone it is assigned to may mark it done.
- A Guest never adds family records and never changes one that isn't theirs
  to complete.
- Only the owner can take a family record back to private (a Parent doing
  that to someone else's record would make it vanish from their own view).
"""

from typing import Any, Literal

from fastapi import HTTPException

from services import features_service
from services.store.scoped import FAMILY, FAMILY_STORE, PRIVATE, ScopedCollection

Scope = Literal["private", "family"]
ListScope = Literal["mine", "family", "all"]

_NO_PERMISSION = "You don't have permission to change this."


def _family_role(user: dict) -> str:
    return features_service.normalize_role(user.get("feature_role"))


def is_parent(user: dict) -> bool:
    return user.get("role") == "admin" or _family_role(user) == "member"


def is_guest(user: dict) -> bool:
    return user.get("role") != "admin" and _family_role(user) == "guest"


def store_for(user: dict, scope: str | None) -> str:
    """The store name old service code expects for this person + scope."""
    return FAMILY_STORE if scope == FAMILY else user["name"]


def require_can_add(user: dict, scope: str | None) -> None:
    if scope == FAMILY and is_guest(user):
        raise HTTPException(status_code=403, detail="Guests can't add family items.")


def find(rows: ScopedCollection, user: dict, item_id: str) -> dict[str, Any] | None:
    """The record's row ({"owner", "scope", "data", "store"}) if this person
    can see it, else None (a private record of someone else's does not exist
    as far as they are concerned)."""
    row = rows.row(item_id)
    if row is None:
        return None
    if row["scope"] == PRIVATE and row["owner"] != user["name"]:
        return None
    return {**row, "store": FAMILY_STORE if row["scope"] == FAMILY else row["owner"]}


def can_edit(user: dict, row: dict[str, Any]) -> bool:
    if row["owner"] == user["name"]:
        return True
    return row["scope"] == FAMILY and is_parent(user)


def can_complete(user: dict, row: dict[str, Any]) -> bool:
    return can_edit(user, row) or (
        row["scope"] == FAMILY and row["data"].get("assigned_to") == user["name"]
    )


def require_can_edit(user: dict, row: dict[str, Any]) -> None:
    if not can_edit(user, row):
        raise HTTPException(status_code=403, detail=_NO_PERMISSION)


def change_scope(rows: ScopedCollection, user: dict, row: dict[str, Any], new_scope: str) -> bool:
    """Apply a requested scope change after checking it is allowed. Returns
    True when the scope actually changed."""
    if new_scope == row["scope"]:
        return False
    require_can_edit(user, row)
    if new_scope == PRIVATE and row["owner"] != user["name"]:
        raise HTTPException(
            status_code=403, detail="Only the person who added this can make it private again."
        )
    require_can_add(user, new_scope)
    return rows.set_scope(row["data"]["id"], new_scope)


def listing(rows: ScopedCollection, user: dict, which: str) -> list[dict[str, Any]]:
    """Records this person sees, each with "scope" and "owner": "mine" = their
    private ones, "family" = the family's, "all" = both."""
    items = rows.visible(user["name"])
    if which == "mine":
        return [i for i in items if i["scope"] == PRIVATE]
    if which == "family":
        return [i for i in items if i["scope"] == FAMILY]
    return items


def described(rows: ScopedCollection, record: dict[str, Any]) -> dict[str, Any]:
    """One record as the API returns it: with its current scope and owner."""
    row = rows.row(record["id"])
    if row is None:
        return record
    return {**row["data"], "scope": row["scope"], "owner": row["owner"]}
