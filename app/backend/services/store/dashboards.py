"""Custom dashboards and dashboard templates (were Dashboards/*.json per
person, plus one global templates file).

DASHBOARDS  a store's dashboards (owner = account name or "_household")
TEMPLATES   dashboard templates; owner "_global" holds the instance-wide ones
"""

from services.store.collection import ListDoc

DASHBOARDS = ListDoc("dashboards", "dashboards")
TEMPLATES = ListDoc("dashboard_templates", "templates")
