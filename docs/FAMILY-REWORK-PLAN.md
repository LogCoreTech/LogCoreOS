# LogCoreOS family rework: PostgreSQL + markdown, fewer modules, one family model

Approved by the maintainer 2026-11-29. Milestones: `docs/TASKS.md` → Now → "Family rework". Work happens on the `family-rework` branch until the import rehearsal passes.

## Context

LogCoreOS is family-only now, but its framework still carries the mixed-use past: free-form modules, a separate
shared "pool" user, business-style tools, and everything stored as JSON/markdown files. The maintainer wants it reworked so
it fits a family, can merge with the library (the maintainer's wider setup: a business hub, this family app, and a separate AI + library app), and
stays free and generic for other families. Decisions (maintainer, planning interview, 2026-11-29):

**Remove:** n8n entirely (Automations page + inbox, container, `X-Automation-Token` API; per-person MCP keys stay as the
one outside door) · demo mode (keep the "Example:" starter items) · the custom Assets module · the Household module and
its `_household` pool · Infisical · the custom role editor.
**Keep:** Home Assistant (optional) · Mod Store · Appearance options · custom dashboards (as an extra).
**Merge / reshape:**
- Sharing: every item is **Mine or Family**; a Family view shows everything shared.
- Home screen: a set **Today** screen; custom dashboards optional.
- Journal + Notes: one document store, two screens.
- Contacts: a family address book (people, family links, birthdays + anniversaries with reminders, Profile). Each person
  gets a **profile with a knowledge section the AI maintains** (library-style). CRM parts go.
- Finance: **one family budget + private money per person**, no multiple books. **Kids can only add expenses on their
  own book** (maintainer, 2026-11-29); they don't see or touch family money.
- Homes, specialized: rooms, appliances/systems + warranties, a maintenance schedule that creates family tasks, home
  documents, projects with costs from Finance.
- Roles: three defaults **Parent / Kid / Guest**, plus per-account permission changes on top.
**Data:** records in **PostgreSQL**; writing (notes, journal, profile knowledge, library pages, AI memory) stays
**markdown**, indexed in the database. Library pages are one more document kind.
**Rollout:** one major version, one-time migration, rehearsed on a copy of the family data, old files kept; publish the
release when proven (still behind the existing data gate).

On the maintainer's own instance the old Business files, `_team` and a leftover test user are zipped into backups and
removed from the live data by hand. Public code keeps its skip guards.

## Architecture

- **PostgreSQL 17** as a new compose service (`postgres:17-alpine`, named volume `pgdata`, `mem_limit: 512m`,
  `shared_buffers=128MB`, healthcheck; app `depends_on` healthy). As built (stage 0, 2026-11-30): the app reaches it
  over a **unix socket in a shared volume**; the server listens on no network address and needs no password, so an
  existing instance updates into it with nothing new in `docker/.env`. `DATABASE_URL` is listed explicitly in the app's
  environment (compose only passes listed vars) and can point at any other PostgreSQL. Extensions: `pg_trgm` now, `pgvector` later for library/AI search.
- **Driver:** `psycopg[binary]` 3 + `psycopg_pool`, sync (routes are sync `def`s). Plain parameterized SQL, no ORM.
- **Schema migrations:** hand-rolled, numbered `.sql` files in `app/backend/migrations/sql/`, a `schema_migrations`
  table, `pg_advisory_lock`. Unlike today's file migrations, a failed schema migration **stops startup**.
- **Store layer:** one module per record family in `app/backend/services/store/` (dict in / dict out: `list`, `get`,
  `insert`, `update`, `delete`). Services call the store, never files or SQL directly. This is where today's bypasses
  get closed (11 files read `tasks.json` directly; `events_service` has a lost-update window).
- **Tables:** real columns for what the new design needs (ids, `scope` family/private, `owner_user_id`, foreign keys,
  dates, money in integer cents, status) plus a `data jsonb` column for the long tail, so service return shapes stay
  stable and the port is mechanical. Reworked modules (people, finance, homes) get proper columns from the start.
- **One sharing model:** `scope` + `owner_user_id` on every record. Gone: the `_household` pseudo-user, share entries and
  the accept step, `hidden_from`, `contributors`, the five rebuilt `*_index.py` caches, `pool_edit`.
- **Users by id:** a `users` table (from `auth.json`); records reference user ids, not folder names.
- **Documents (markdown):** files stay the source of truth for the body and front matter. A `documents` table indexes
  them: `kind` (note | journal | library | profile | memory), path, title, `person_id`, `journal_date`, scope, owner,
  status, last_updated, tags, hash/mtime, `tsv` full-text + trigram on titles. Written through on save; a reconcile scan
  at startup and nightly picks up files edited by hand. A small front-matter parser is new (`last_updated`, `status`,
  `source`). The library's line conventions (dated lines, `[read]`, "was, until") stay a markdown convention.
  Replaces the `_tags.json` / `_archive.json` / `_shares.json` side files. Renaming a note no longer changes its identity.
- **Files (binaries):** `files` + `file_links` tables (photo, receipt, manual, warranty); bytes stay on disk under `brain/`.
- **Search:** keep `search_service`'s provider fan-out; each provider becomes a SQL query (`websearch_to_tsquery` + trigram
  so substring matches still work).
- **Trash, user deletion:** become single transactions (closes today's documented crash windows).
- **Stay as files:** secrets and box config (`hosting.json`, `ai_settings.json`, VAPID keys, update status), the private
  layer, uploaded binaries, markdown bodies.
- **Backup / export:** `backup.sh` adds a `pg_dump -Fc`; the per-user export writes records out as JSON in today's file
  layout, so an export stays readable without the app.

### Tables (first cut)

| Area | Tables |
|---|---|
| Core | `users`, `user_permissions` (per-account overrides), `revoked_tokens`, `api_keys`, `push_subscriptions`, `audit_log`, `kv` (features, installed modules, settings), `notifications`, `trash` |
| People | `people`, `person_private` (only the linked user reads it), `person_links` (relation, started_on = anniversary), `reminders` |
| Documents | `documents`, `files`, `file_links`, `tags` |
| Planning | `tasks`, `task_completions`, `events` (+ recurrence), `goals`, `goal_values`, `goal_snapshots` |
| Money | `accounts` (owner null = family), `categories`, `transactions`, `transfers`, `budgets`, `recurring_bills`, `planned_items`, `payee_rules`, `bank_connections`, `bank_account_links` |
| Homes | `homes`, `rooms`, `home_items`, `warranties`, `maintenance_plans`, `home_projects` |
| Screens / AI | `dashboards`, `dashboard_blocks`, `dashboard_templates`, `chat_sessions`, `agent_runs`, `pending_turns` |

### How old instances and old migrations are handled (decided while building stage 2)

- The file-era migrations (`migrations/runner.py`, the `mNNN` functions in module manifests) are **frozen and file-only**. They use `migrations/legacy.py` instead of services, so on an upgrading instance they finish on the JSON files first.
- `migrations/importer.py` then copies each record family into the database **once**, at startup, all pending families in one transaction; it is written family by family as each service is ported, so the branch always boots on both a fresh and a file-era brain. Stage 9 adds the automatic archive before the first import, per-store count checks and the rehearsal on real data.
- The mechanical port uses three generic stores (`kv`, `user_kv`, `Collection`) that mirror `read_json` / `update_json`; reworked modules (people, money, homes, documents) get their own tables with real columns.

## Stages (each ends green: backend suite + black/isort, frontend lint + scratch build)

**0. Ground work — done 2026-11-30.** Postgres in compose and in `docker/test/run.sh` (sidecar with its data in
memory, one database per xdist worker, tables emptied after each test that used them); psycopg in `requirements.txt`;
`services/db.py`; the schema runner (`migrations/schema.py`, numbered files in `migrations/sql/`, a module's own in
`module_packages/<id>/sql/`); the first store (`services/store/kv.py`); `testkit.seed()` / `testkit.dump()` for the
69 test files that assert on files today; `backup.sh` adds a database dump (restore steps in its header);
`docker/test/scratch.sh` runs a throwaway app + database for browser checks.

**1. Removals on the current file backend** (about 13,000 lines out before anything is ported). Order from the
removals map, each step green, each with a cleanup migration (next free number **m037**):
   1. **Demo mode** (~350 lines): `demo_reset.py`, `docker/demo_reset.sh`, `DemoBanner.jsx`, demo-login in
      `routers/auth/session.py`, the cost guard in `ai_provider.py`. `seed_data_service.py` stays.
   2. **n8n** (~3,300 lines): `module_packages/automations/` (both sides), `n8n_service.py`, `automations_config.py`,
      the two `router_automation.py` files, the token endpoints in `admin_settings.py`, scheduler jobs, the Hosting
      cards, the compose service, `launch.sh`/`update.sh` n8n code. Before Infisical, because the two call each other.
      Add "Automations" to the permanent folder skip lists (`routers/brain.py`, `agent_service.py`). Release note: the
      next update stops the old n8n container (its data volume stays).
   3. **Infisical** (~620 lines): `infisical_loader.py`, `routers/infisical.py`, the Hosting card, compose/env lines.
   4. **Assets** (~9,800 lines): the module, three services, pickers, the `linked_assets` contact block, asset subjects
      on dashboards, asset handling in user deletion. `asset_id` on tasks/transactions stays as unread data; old
      `Assets/` folders stay on disk, export-only. Fix the catch-all at `components/Layout.jsx:117` (it sends every
      unknown share reply to the assets API).
   5. **Fixed roles** (~800 lines): `ROLE_DEFAULTS` for Parent / Kid / Guest in code, per-account
      `module_overrides` that can switch a module on **or** off (today's list can only switch off), the role editor
      and roles CRUD removed. Migration keeps everyone's effective access the same (member→Parent, guest→Guest, a
      custom role→nearest default + overrides). Also fixes a live bug the research found: a new user shows as "guest"
      in Admin but actually gets member access, because the role is never saved.
   - Every removal migration also: strips the removed dashboard block types (a dashboard holding an unknown block can't
     be saved), drops the module from installed lists/role maps/shortcuts, and cleans stored MCP grants (editing a key
     that names a removed group errors today).
   - The Household removal waits for stage 3: it is far simpler once every record has a `scope` column.

**2. Store layer + port, family by family:** users/auth → tasks → events → goals → tags → notifications/trash →
dashboards → chats/agent state. Each family: store module, SQL, service switched over, tests moved to `seed`/`dump`.

**3. One family model:** a true per-item flag (not a hidden pool store): `scope` on every record; the Household
module, `/api/v1/shared`, `pool: bool` flags, `pool_edit`, the `"household"` share target and the accept step all go.
Who may edit a Family item: its owner, any Parent; a Kid edits their own and completes what's assigned to them.
Frontend: one `ScopeToggle` component on every create/edit form, and a Family view replacing the Household page.
People rows live on their own (a person survives their account being deleted, which is why self-contacts sat in the
pool until now). Bank connections belong to a Parent and feed family or private accounts. One family priority list.

**4. Documents:** the `documents` index, front-matter parser, Notes + Journal on one store (two screens), library and
profile kinds, AI memory files indexed as `memory`. Library import command: point it at a folder of markdown pages,
it files pages as `library`, people pages onto their `people` rows. Public code ships no family content.

**5. People:** address book + family links + birthday/anniversary reminders; Profile = the user's own person;
`person_private`; the profile knowledge section (markdown, AI tools `person_note_add` / `person_profile_read`, people
read their own, parents read all). Contacts' CRM parts (interactions, follow-ups, career, company fields, custom
fields, CSV, shares) removed; open follow-ups become tasks linked to the person.

**6. Money:** accounts/categories/transactions/budgets/bills on the new tables; family budget + private space per
person; **Kid rule: a Kid sees and adds expenses only in their own book**; bank sync kept (parents manage). Books,
book shares, caps and between-book transfers removed (transfers between accounts stay).

**7. Homes:** rooms, items (appliances/systems), warranties with reminders, maintenance plans that create family
tasks, home documents, projects whose cost is the sum of linked transactions. Money fields converted from float
dollars to cents.

**8. Today screen:** set home page (my tasks, family events, due soon, birthdays, maintenance due, money at a glance);
custom dashboards stay under their own menu item. Blocks for removed modules dropped.

**9. The one-time import + cleanup.** At first boot of the new version: file-era migrations run to the end → automatic
`brain/` tar → importer in **one transaction** (keeps ids, verifies per-store counts, writes an import log and a
`_system/db_imported.json` marker) → the app never reads the old JSON again; files stay in place. `_household` items
import as `scope=family`; personal items as `private`; the first admin becomes Parent. Skips `Business/` and `_team`.
(The maintainer's instance also gets its old Business/_team/test-user data zipped and removed, by hand.)

**10. Docs, help, release prep:** AGENTS, MEMORY (decision entries; the 11-15 "roles unchanged" rule replaced), MAP,
API, TESTING, MODULE_AUTHORING (store layer, scope, Postgres tables for modules, layer modules get a schema hook),
help.json, CHANGELOG (breaking: new major version, Postgres required, what was removed, how to export first),
`update.sh` note that rollback after the import loses post-import changes (restore from the pre-import tar instead).
Private-layer modules can move onto the store layer too (a layer schema hook).

## How I'll run it

- Multi-session work. Milestones go into `LogCoreOS/docs/TASKS.md` so any session can pick up at the next stage.
- Build on a branch (`family-rework`), not `master`, because the maintainer's instance tracks `master` by hand and the public
  repo should stay installable until the import is proven. Merge when stage 9's rehearsal passes.
- Screens (Today, Family view, People profile, Money, Homes) are checked at 320 and 1280 px before anything goes live.

## Verification

- Every stage: backend suite on Postgres (`docker/test/run.sh`), black/isort, frontend lint, scratch build, plus any
  private-layer tests.
- Import round-trip test: a file-era brain fixture → importer → export → compared field by field.
- **Rehearsal on a copy of real family data** (scratch instance on port 8010 + scratch Postgres): counts per store
  match, every screen opens, layer modules still work, a second Parent sees Family items and not the first one's private
  ones, a test Kid account sees only its own book, second boot changes nothing.
- Playwright pass at phone and desktop width; no sideways scroll at 320 px.
- After go-live on the maintainer's instance: health, counts vs the pre-import tar, a note/journal edit lands in the file and the index,
  nightly `pg_dump` appears in the backup.

## Assumptions the maintainer saw and left as they are

- Parents can see a Kid's book (kids can't see anyone else's money).
- Role defaults (each changeable per account): **Parent** = everything + Admin. **Kid** = Tasks, Calendar, Goals,
  Notes, Journal, Chat, Today, their own money book; no family money, no Admin, no Home Assistant, no People editing.
  **Guest** = Today, Family tasks and calendar only.
- Existing admin and member accounts become Parents.
- "Family" means everyone with an account except Guests; Guests see only what a Parent turns on for them.
- Chat archives stay markdown files; only the session list moves to the database.
- Interactions history is exported to each person's profile notes before the CRM tables are dropped (keep-all-data).

## Maintainer's answers after go-live (Review, 2026-12-03)

- **Mine / Family screens** (stage 3 switch on every task and event, Family page): "Good, keep going."
- **Today as the home page** (stage 8): "Good", kept as built.
- **Notes shared with only some people** (stage 4b import rule): "Private + notice (as built)", **with a new requirement**
  in his note: "I still want the share to work with individuals as well."
  - **Requirement:** sharing with chosen people must keep working. Beside Mine and Family, the writer can share an item
    with one or more chosen accounts (example: a gift-ideas note shared with one parent, hidden from the kids). This
    reverses part of "One sharing model" above, where per-person share entries were removed.
  - Rules carried over from the import: never widen who sees an item without the writer doing it; a narrowed share
    tells the people who lose access; Guests only see what a Parent turns on.
  - To settle with the maintainer before building: which kinds get it (notes at least; tasks, events, contacts?),
    whether the chosen person must accept (the old accept step was removed), and whether Parents see a Kid's
    chosen-people shares. Tracked in `docs/TASKS.md` under the family rework.
