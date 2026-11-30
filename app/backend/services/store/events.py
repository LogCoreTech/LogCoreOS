"""Calendar events (was Calendar/events.json per person)."""

from services.store.collection import ListDoc

EVENTS = ListDoc("events", "events")
