# Skill: Life Priorities

Surfaces the 3 most pressing tasks for a person, ranked by what they've said matters most to them.

Since the family rework (2026-11-30) tasks live in the app's database, not in `Tasks/tasks.json`. Old
`tasks.json` files left in a Brain are a frozen copy from before the update: never read or edit them. Go through
the app instead.

---

## How to get the answer

- **In the app's AI chat:** the task tools do it (`get_top3_tasks`, `get_scored_tasks`, `list_tasks`, `add_task`, `update_task`). The ranking
  is computed by `services/priority_service.py`.
- **From outside (MCP or the API with a personal key):** `GET /api/v1/tasks/top3` for the top 3, `GET /api/v1/tasks/scored`
  for every pending task with its score, `GET /api/v1/tasks?scope=mine|family|all` for the lists.

## How tasks are ranked

Each person orders their life categories (base set: Religion, Family, Job, Personal Growth, Hobbies; they may add
and reorder) under **Priorities** on their Profile. A "Reorder today" override in the app applies to the current
day only.

```
category_weight = (total_categories - position_index)   # position 0 = highest weight
priority_weight:  High=3, Medium=2, Low=1
urgency_bonus:    overdue=10, due_today=5, due_this_week=2, no_due_date=0

final_score = (category_weight × priority_weight) + urgency_bonus
```

Top 3 = the three highest scores among pending tasks the person can see as theirs: their private tasks, plus
family tasks assigned to them (or added by them and not handed to anyone).

## When explaining the top 3

Say in one line each why a task ranks where it does (its category's place in their order, its priority, and how
soon it's due). If they say "today put Job first", use the app's Reorder today, or apply it for the conversation
only.
