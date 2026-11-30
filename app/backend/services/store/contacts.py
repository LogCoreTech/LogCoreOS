"""Contacts: the family address book (was Contacts/contacts.json per person
plus the shared household pool's).

CONTACTS      one row per person or place; Mine or Family like tasks
              (services/store/scoped.py). A person's own entry ("self
              contact", `self_of` = their account name) is a family record.
INTERACTIONS  logged calls/visits per store (was Contacts/interactions.json);
              goes away with the People rework (stage 5)
CUSTOM_FIELDS_KEY  the admin-defined extra fields (kv), also going in stage 5
"""

from services.store.collection import ListDoc
from services.store.scoped import ScopedDoc

CONTACTS = ScopedDoc("contacts", "contacts")
INTERACTIONS = ListDoc("contact_interactions", "interactions")
CUSTOM_FIELDS_KEY = "contact_custom_fields"
