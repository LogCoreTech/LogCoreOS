"""The Family module's dashboard blocks: the family's open tasks and the
family's goals. (They were `household_tasks` / `household_goals` on the old
Household module; the importer renames stored blocks.)"""

from module_packages.goals.backend import service as goals_service
from services import task_service
from services.dashboard_blocks.registry import (
    BlockRenderCtx,
    BlockRenderResult,
    BlockSpec,
    register,
)
from services.store.scoped import FAMILY_STORE


def resolve_family_tasks(ctx: BlockRenderCtx) -> BlockRenderResult:
    all_tasks = task_service.list_tasks(FAMILY_STORE)
    pending = [t for t in all_tasks if t.get("status") == "pending"][:5]
    return BlockRenderResult(ok=True, data={"tasks": pending})


def resolve_family_goals(ctx: BlockRenderCtx) -> BlockRenderResult:
    user = {"name": FAMILY_STORE}
    roots = goals_service.get_root_goals(FAMILY_STORE)
    goals = [
        {**g, "progress": goals_service.compute_progress(FAMILY_STORE, g, user)} for g in roots
    ]
    return BlockRenderResult(ok=True, data={"goals": goals})


register(
    BlockSpec(
        type="family_tasks",
        label="Family Tasks",
        category="live_aggregate",
        resolver=resolve_family_tasks,
        module="family",
    )
)
register(
    BlockSpec(
        type="family_goals",
        label="Family Goals",
        category="live_aggregate",
        resolver=resolve_family_goals,
        module="family",
    )
)
