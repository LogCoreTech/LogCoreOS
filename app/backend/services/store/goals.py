"""Goals (was Goals/goals.json per person).

The daily progress snapshots (was Goals/goal_progress_history.json) are one small
capped document per person in user_kv under PROGRESS_KEY:
{"entries": [{"date": "YYYY-MM-DD", "pct_by_goal": {goal_id: pct}}]}.
"""

from services.store.collection import ListDoc

GOALS = ListDoc("goals", "goals")
PROGRESS_KEY = "goal_progress_history"
