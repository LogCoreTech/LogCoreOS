"""Tasks (was Tasks/tasks.json and Tasks/tasks_history.json per person).

TASKS    one row per open or done-but-not-yet-archived task
HISTORY  archived completed tasks, oldest first (append-only; a task can be
         archived more than once over time, so rows are kept by position)
"""

from services.store.collection import ListDoc
from services.store.scoped import ScopedDoc

TASKS = ScopedDoc("tasks", "tasks")
HISTORY = ListDoc("task_history", "tasks", keyed=False)

# Today's own category order, when a person overrides it for the day
# (was Tasks/daily_override.json): {"order": [...], "date": "YYYY-MM-DD"}.
DAILY_OVERRIDE_KEY = "tasks_daily_override"
