// Mine or Family: the same rules the backend enforces
// (app/backend/services/family_scope.py), so the screens only offer what
// will work. The backend is still the one that decides.
//
// Every task and event comes back with `scope` ("private" | "family") and
// `owner` (the account that added it).

export const PRIVATE = 'private'
export const FAMILY = 'family'

export function isFamily(item) {
  return item?.scope === FAMILY
}

// Parents: admins, and anyone whose family role is Parent (stored as
// "member", and the default when nothing is stored).
export function isParent(user) {
  if (!user) return false
  if (user.role === 'admin') return true
  const role = (user.featureRole || 'member').toLowerCase()
  return role === 'member' || role === 'parent'
}

export function isGuest(user) {
  return !!user && user.role !== 'admin' && (user.featureRole || '').toLowerCase() === 'guest'
}

// The owner always; for a family item also any Parent.
export function canEditItem(user, item) {
  if (!user || !item) return false
  if (!item.scope) return true // an item from before scopes: treat as the user's own
  if (item.owner === user.name) return true
  return isFamily(item) && isParent(user)
}

// Whoever may edit it, plus the person a family task is assigned to.
export function canCompleteItem(user, item) {
  return canEditItem(user, item) || (isFamily(item) && !!item.assigned_to && item.assigned_to === user?.name)
}

// Only the owner can take a family item back to private.
export function canMakePrivate(user, item) {
  return !!user && (!item?.owner || item.owner === user.name)
}
