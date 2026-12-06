---
name: database-engineering
description: Mufta.az database rules for PostgreSQL, SQLAlchemy 2.x and Alembic. Use for any Mufta.az work on data models, tables, constraints, indexes, queries, transactions, row locking, concurrency (e.g. single accepted quotation), money/time types, audit and status history, Alembic migrations, test databases, or backups. Takes precedence over generic SQL/Postgres skills for this project.
---

# Mufta.az database engineering

`CLAUDE.md` is the source of truth; this skill applies it to the data layer.
`DESIGN.md` is a draft: its tables and fields are proposals until approved.
Do not assume exact table names, column names, or enum values until the data
model is established (CLAUDE.md §6).

## 1. Fixed constraints (CLAUDE.md §2)

- **PostgreSQL is the only operational database.** Never introduce Oracle
  (drivers, SQL dialect, configuration, docs), even if a requirement document
  mentions it. Those mentions are legacy (CLAUDE.md §12).
- Do not add another persistence system (vector store, Redis as a source of
  truth, document DB) without explaining why and getting approval. This
  includes PostgreSQL extensions that change architecture, such as pgvector:
  ask first.
- SQLAlchemy is the ORM. Alembic is the only way to change the schema.
- Database configuration comes from the environment. Never hardcode
  credentials or connection strings.

## 2. SQLAlchemy models

- Use SQLAlchemy 2.x typed declarative style (`Mapped[...]`,
  `mapped_column(...)`).
- Every column states `nullable` explicitly when it matters to the domain.
  Do not rely on defaults you have not thought about.
- Models belong to the persistence layer of their module. Other modules do not
  import them (see the `backend-development` skill).
- Keep ORM models separate from Pydantic API schemas.
- Define relationships deliberately. Avoid lazy-loading surprises: load what
  a use case needs explicitly (`selectinload` / `joinedload`) and watch for
  N+1 queries in list endpoints.
- Use one consistent naming convention for constraints and indexes (set a
  `MetaData(naming_convention=...)`) so Alembic generates stable names.

## 3. Types

| Concern | Use | Avoid |
|---|---|---|
| Money | `NUMERIC(p, s)` / `Decimal`, plus an explicit currency where needed | `float`, `REAL`, `DOUBLE` |
| Timestamps | `TIMESTAMPTZ` (`DateTime(timezone=True)`), stored in UTC | Naive datetimes |
| Status / lifecycle | A constrained type (PostgreSQL enum or `CHECK` constraint). Agree on the approach once and use it everywhere | Free-text status strings |
| IDs | One project-wide choice (e.g. UUID or bigint identity), applied consistently | Mixed ID strategies |
| Durations | `INTERVAL` or an integer with a documented unit | Ambiguous units |
| Locations | Plain lat/lon numeric columns unless PostGIS is approved | Adding PostGIS silently |

The currency and the ID strategy are design decisions: follow the approved
design or ask.

## 4. Constraints protect real invariants (CLAUDE.md §6)

Put invariants in the database, not only in Python:

- Foreign keys for all references, with deliberate `ON DELETE` behaviour
  (usually `RESTRICT` for business records; never cascade-delete audit or
  financial history).
- `CHECK` constraints for non-negative amounts, valid ranges (e.g. review
  ratings), and simple state rules.
- **Single accepted quotation per repair request:** a partial unique index,
  e.g. unique on the request ID `WHERE status = 'accepted'` (names
  illustrative), plus a unique booking per request where the design requires
  it.
- **One review per eligible booking:** unique constraint on the booking
  reference.
- Unique constraints for natural keys that must not duplicate (e.g. a user's
  email, normalized).

## 5. Indexes

- Index every foreign key used in joins or filters.
- Add indexes from real query patterns: garage eligible-request lists,
  customer request lists, status filters, created-at ordering for pagination.
- Use composite or partial indexes where a query always filters on the same
  condition.
- Do not add speculative indexes. Each has write cost. Check with
  `EXPLAIN (ANALYZE, BUFFERS)` against realistic data when performance matters.

## 6. Transactions and concurrency

- A service-layer use case owns its transaction. Repositories never commit.
- Operations that must succeed or fail together run in a single transaction
  (CLAUDE.md §6).
- **Competing operations** (accept quotation vs. submit/edit/withdraw a
  quotation; approve vs. withdraw additional work; complete booking vs. a
  pending approval):
  - Lock the parent row first with `SELECT ... FOR UPDATE`
    (`with_for_update()`), then re-check state, then write.
  - Use one documented lock order across the codebase (e.g. repair request →
    quotation → booking) to avoid deadlocks.
  - Prefer conditional updates (`UPDATE ... WHERE status = :expected`) and
    check the affected row count.
  - Keep the database constraint as the final safety net and translate a
    constraint violation into a clean domain error.
- **Retries and duplicates:** design retry-sensitive writes so a repeated
  request returns the existing result instead of creating a second record.
  The exact mechanism (natural unique keys vs. an idempotency-key table) is a
  design decision. Follow the approved design.
- Keep transactions short. Never call external services (object storage, AI
  providers, notifications) while holding row locks. Do them before, or after
  commit.

## 7. Audit and status history

- Status changes for repair requests, bookings and additional-work approvals
  are recorded as append-only history rows: who, what transition, when, and
  relevant amounts (CLAUDE.md §4).
- Write the history row in the same transaction as the state change.
- History rows are never updated or deleted by application code.

## 8. Alembic migrations

- Every schema change gets a migration in the same change set. Never edit a
  production schema by hand (CLAUDE.md §2).
- Autogenerate is a draft: always read and correct it. It misses or mangles
  enum changes, server defaults, partial indexes, `CHECK` constraints, and
  renames (it emits drop + add, which loses data).
- Each migration has a working `downgrade()` unless irreversibility is
  documented in the migration.
- One logical change per migration. Clear message names.
- Never edit a migration that has been applied in a shared environment. Write
  a new one.
- Data migrations: batch large updates; make them idempotent; separate schema
  and data steps when a backfill is needed (add nullable → backfill → add
  `NOT NULL`).
- For large tables, prefer `CREATE INDEX CONCURRENTLY` (in a non-transactional
  migration) and avoid long exclusive locks.
- Test migrations: upgrade from empty to head, and downgrade one step and back
  up again, against a PostgreSQL test database.

## 9. Test databases (CLAUDE.md §11)

- Tests run against **PostgreSQL**, never SQLite, because constraints, locking
  and types differ.
- Use an isolated test database (e.g. Docker container) created from Alembic
  migrations, not `create_all()`, so migrations are exercised.
- Isolate tests with per-test transactions/rollback or truncation. Concurrency
  tests need real separate connections/sessions.
- Never point tests at production or shared data.

## 10. Operations

- Plan backups and verify restores periodically (CLAUDE.md §7). A backup that
  has never been restored is not verified.
- Do not run destructive commands (drop, truncate, reset) on any non-test
  database without explicit authorization (CLAUDE.md §10).
- Do not log full rows containing personal data.

## 11. Open decisions (CLAUDE.md §9)

Do not create tables or columns that settle open questions: payments and
refunds, cancellation rules, disputes, garage verification, availability
model, subscriptions. If a model needs one of these, flag it and ask.

## 12. Done checklist

- [ ] PostgreSQL-compatible only; no Oracle; no new persistence system.
- [ ] Types: `Decimal`/`NUMERIC` money, `TIMESTAMPTZ` times, constrained status.
- [ ] Invariants enforced by constraints; FKs indexed.
- [ ] Concurrency handled with locks/conditional updates plus constraints.
- [ ] Alembic migration added, reviewed, upgrade and downgrade tested.
- [ ] Tests run on a PostgreSQL test database.
