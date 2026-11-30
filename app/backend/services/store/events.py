"""Calendar events (was Calendar/events.json per person)."""

from services.store.scoped import ScopedDoc

EVENTS = ScopedDoc("events", "events")
