"""The store layer: one module per record family, the only code that talks SQL.

A store module takes and returns plain dicts (`get`, `list`, `insert`,
`update`, `delete`, plus whatever that family needs). Services call a store;
they never read a records file or write SQL themselves, and routers never call
a store directly. See docs/FAMILY-REWORK-PLAN.md.
"""
