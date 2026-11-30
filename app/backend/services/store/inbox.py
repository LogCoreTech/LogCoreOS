"""Notifications and trash (was notifications.json and Trash/trash.json per person).

NOTIFICATIONS  a person's notification inbox, oldest first (the service caps it)
TRASH          soft-deleted records waiting out their restore window; the
               deleted record itself is in each entry's "payload". Deleted
               files (photos, attachments) stay on disk under Trash/files/.
SUGGESTIONS_KEY  a person's suggestion settings, one user_kv document
"""

from services.store.collection import ListDoc

NOTIFICATIONS = ListDoc("notifications", "notifications")
TRASH = ListDoc("trash", "entries")
SUGGESTIONS_KEY = "suggestions"
