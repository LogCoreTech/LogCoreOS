"""Calendar time blocks (repeating weekly stretches of a person's time).
Table from module_packages/calendar/sql/0001_time_blocks.sql."""

from services.store.scoped import ScopedDoc

TIME_BLOCKS = ScopedDoc("time_blocks", "blocks")
