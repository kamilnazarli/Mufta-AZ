---
name: backend-development
description: Mufta.az backend engineering rules for the Python + FastAPI modular monolith. Use for any Mufta.az backend work — adding or changing domain modules, services, business rules (quotations, bookings, repair tracking, additional-work approvals, reviews), FastAPI routes and dependencies, configuration, file uploads, logging, or health checks. Takes precedence over generic FastAPI/Python skills for this project.
---

# Mufta.az backend development

`CLAUDE.md` is the source of truth. This skill explains how to apply it to
backend code; it never overrides it. If anything here seems to conflict with
`CLAUDE.md`, follow `CLAUDE.md` and point out the conflict.

`DESIGN.md` is a **draft**. Items marked *Proposed* or *OPEN* there are not
approved decisions (CLAUDE.md §12). Do not implement OPEN items, and get
confirmation before relying on Proposed ones.

## 1. Fixed constraints (CLAUDE.md §2, §5)

- Python + FastAPI. No Django, Flask, or other framework.
- One deployable backend: a **modular monolith**. No microservices, no
  separate deployable workers unless approved.
- PostgreSQL via SQLAlchemy; schema changes via Alembic (see the
  `database-engineering` skill).
- S3-compatible object storage for uploads.
- AI provider code lives behind adapters (see the `ai-engineering` skill).
- Do not add a dependency without explaining why it is needed (CLAUDE.md §10).

## 2. Layering (CLAUDE.md §5)

Every module uses the same five layers. Dependencies point inward only.

| Layer | Contains | Must not contain |
|---|---|---|
| API | Routers, Pydantic request/response schemas, dependency wiring, HTTP-level validation, mapping domain errors to HTTP errors | Business rules, SQL, ORM queries |
| Application/service | Use cases: one function/method per business operation; transaction boundaries; authorization decisions; calling other modules' public interfaces | HTTP objects (`Request`, `Response`), Pydantic API schemas as inputs where avoidable |
| Domain | Business rules, lifecycle/state transitions, value calculations (e.g. quotation totals), domain exceptions | I/O, FastAPI, SQLAlchemy sessions |
| Persistence | SQLAlchemy models, repository/query functions | Business decisions |
| Infrastructure | Object storage, geocoding/maps, notifications, AI provider clients, any future payment adapter | Business rules |

Rules:

- A router calls one service function and maps the result to a response
  schema. Keep routers short.
- A service owns the transaction for its use case (commit or roll back
  together). Do not commit inside repositories.
- Domain code is plain Python and unit-testable without a database.
- API schemas and SQLAlchemy models are separate classes (CLAUDE.md §6).
  Convert between them explicitly.

## 3. Module boundaries

The suggested modules are listed in CLAUDE.md §5 (auth/users, vehicles,
garages and service catalog, repair requests, matching, quotations,
bookings, repair tracking, additional-work approvals, payments and refunds,
reviews, notifications, administration, FAQ/RAG). Adjust only when the real
implementation justifies it.

- Each module exposes a small public interface, e.g. a `service` module or
  explicitly exported functions. Other modules import only that interface,
  never another module's models, repositories, or internal helpers.
- Read-only cross-module needs go through a query function on the owning
  module, not a direct join from another module's code, unless a documented
  decision says otherwise.
- No circular imports. If two modules need each other, move the shared
  concept to the module that owns it, or have the caller pass the data in.
- Do not create shared "utils" dumping grounds. Shared code goes in a named,
  purpose-specific place.
- Do not create abstractions (base classes, generic repositories, event
  buses) without a concrete need (CLAUDE.md §5).

Do not assume exact package paths or names until the repository layout is
approved. Follow the existing layout once it exists.

## 4. FastAPI practice

- Use dependencies for cross-cutting concerns: database session, current
  authenticated user, role checks, pagination parameters.
- One database session per request, provided by a dependency and closed
  reliably.
- Settings come from environment variables through one typed settings
  object (e.g. pydantic-settings, which needs approval as a dependency).
  Never hardcode credentials, URLs, or keys. Never commit `.env` files.
- Async: be consistent. Do not call blocking I/O (sync SQLAlchemy, `requests`,
  file I/O, CPU-heavy work) inside `async def` routes. Choose sync or async DB
  access deliberately for the whole app and follow the existing pattern.
- Register a single exception handler layer that maps domain exceptions to the
  project's error format (see the `api-design` skill). Never return stack
  traces or internal messages.
- Provide liveness and readiness health checks that reveal no secrets or
  internal details (CLAUDE.md §7).

## 5. Business rules the backend must enforce

These come from CLAUDE.md §3–4. Exact transitions, enum values and field
names are **not** decided; take them from the approved design or ask.

- **Lifecycle.** The product lifecycle is Requested → Quoted → Booked →
  In Repair → Completed (CLAUDE.md §4). Put allowed transitions in one place
  in the domain layer and reject anything else. Do not invent exceptional
  states, cancellation behaviour or refunds (CLAUDE.md §9).
- **Quotation totals.** The server calculates the total from the itemized
  lines (labor, parts, diagnostic). Never trust a client-sent total; if the
  client sends one, validate it and reject mismatches. Use `Decimal`, never
  `float`, for money.
- **One accepted quotation per request.** Accepting must be atomic: lock the
  repair request row, check its state, accept, create the booking, then
  commit, all in one transaction, backed by a database constraint. Retrying
  the same accept must be safe (return the existing result, not a duplicate).
- **Competing operations.** Quotation submit/edit/withdraw must not race with
  accept; take the same lock in the same order.
- **Additional work.** The garage proposes itemized extra work; the customer
  must approve before work proceeds. Record proposal, decision, amounts,
  actor, and timestamps. Block completion or further progress that depends on
  a pending approval.
- **Progress evidence.** Status updates can carry photos; access is limited to
  authorized parties only.
- **Reviews.** Only allowed after an eligible completed booking.
- **Payments.** Not decided (CLAUDE.md §9). Do not integrate a provider, hold
  funds, or invent refund or cancellation rules. Ask first.

## 6. Authorization and security (CLAUDE.md §7)

- Check authorization in the service layer for every protected operation,
  including ownership: a customer only sees their own vehicles and requests;
  a garage only sees requests it is eligible for and its own quotations and
  bookings; admins act within their permissions.
- Do not rely on route-level checks alone, and never on frontend checks.
- Return 404 rather than 403 when revealing existence would leak data, and
  apply this consistently.
- Passwords: Argon2id or bcrypt via a maintained library. Never log or return
  password hashes.
- Authentication is decided (CLAUDE.md §2): server-side sessions stored in
  PostgreSQL, referenced by a random opaque cookie value. Store only a hash
  of the session ID; rotate it on login; delete it on logout; expire idle and
  absolute sessions; protect state-changing requests against CSRF.
- Uploads: enforce size limits, verify content type from the file bytes (not
  the extension or client MIME type), generate server-side object keys, store
  in private buckets, serve through short-lived authorized URLs or an
  authorized proxy.
- Logging: structured logs, request IDs, no passwords, tokens, payment data,
  or unnecessary personal data.

## 7. Unresolved decisions to flag, not guess (CLAUDE.md §9)

Payments and refunds, cancellation rules, disputes, garage verification and
onboarding, notification channels, garage availability, pilot repair
categories, SLAs, legal terms, subscriptions. If a task touches one of these,
stop, describe the gap, and ask the project owner.

## 8. Workflow

1. Read `CLAUDE.md` and the relevant code and docs.
2. Identify the affected modules, API contracts, models, migrations and tests.
3. Check for conflicts with confirmed decisions or §9 open items.
4. For non-trivial work, propose a short plan and wait for agreement.
5. Implement in small steps: domain rule → persistence → service → API.
6. Write tests alongside (see `testing-qa`): success, unauthorized, malformed,
   and race/duplicate cases where relevant.
7. Run formatter, linter, type checks, and tests that exist in the repo.
8. Review the diff for unrelated changes, secrets, debug code, and naming.

Ruff (lint/format) and mypy (types) are suggested tools, but adding them
needs approval if they are not already in the repository.

## 9. Done checklist (CLAUDE.md §13)

- [ ] Behaviour implemented within agreed scope; no invented business rules.
- [ ] Authorization and ownership enforced server-side.
- [ ] Input validated; totals computed server-side with `Decimal`.
- [ ] Multi-step operations transactional; retries safe.
- [ ] Migration added for any schema change.
- [ ] Tests added and run; results reported honestly.
- [ ] Docs updated if contracts, config or workflows changed.
- [ ] No secrets, debug code, or unrelated changes in the diff.
