# Mufta.az development plan — December 2026

Written 2026-12-16 after a review of `main` at 819de30 (CLAUDE.md,
DESIGN.md, README.md, the backend and frontend code, and every check run
locally against PostgreSQL 16). This is an engineering plan, not an owner
decision: items marked **Blocked** wait for the owner and must not be
built before the decision is made.

Status legend: **Done** (built on branch `claude/nifty-lamport-qmivrw`),
**Ready** (no open decision), **Blocked** (named decision needed).

## State found

| Check | Result on 819de30 |
|---|---|
| CI `backend` job | Passed |
| CI `frontend` job | **Failed**: Vitest reported an unhandled error (see P0-1) |
| CI `e2e` job | Skipped, because it needs `frontend` |
| Local `ruff check`, `ruff format --check`, `mypy` | Passed |
| Local `pytest` (PostgreSQL 16, `mufta_test`) | 390 passed |
| Local `npm run typecheck`, `npm run build` | Passed |
| Local `npx vitest run` | 113 passed, **1 unhandled error** (same as CI) |
| Local `npx playwright test` with `E2E_DATABASE_URL` | 11 passed (9 fake-API, 2 real-backend journeys) |

## P0 — failing CI

1. **Done.** *Frontend CI fails on an unhandled error.* `tests/notifications.test.tsx`
   answered `GET /bookings/b-1` with `{}`; the booking page then crashed on
   `booking.proposals.filter` after the test ended. Vitest counts that as
   an error and exits 1, so the `frontend` job failed and the `e2e` job never
   ran. Fix: answer with a 404 and assert the page's not-found state.

## P1 — security and data integrity

2. **Done (with item 5).** *Concurrent garage creation can crash with a 500.*
   `garages.admin._free_slug` reads the taken slugs and then inserts; two
   garages with the same name created at once both pick the same slug and
   the loser hits the unique constraint as an unhandled `IntegrityError`.
   Harmless from the CLI, real once garages are created from the web.
   Fix: catch the slug conflict and retry with the next free slug.
3. **Blocked — owner decision (DESIGN.md D-22, suspension semantics).** *A suspended garage
   can still be booked.* Suspension removes a garage from listings and new
   requests (eligibility), but `repair_requests.service.accept_quotation`
   does not re-check the garage, so a customer can still accept an offer
   the garage sent before it was suspended, and a suspended garage keeps
   working its bookings and can send offers on requests it already
   received only if it is still eligible (it is not, so new offers are
   refused). What should suspension do to (a) offers already sent,
   (b) bookings in progress, (c) the staff's logins and messages? Building
   the admin suspend button (item 5) does not change today's behaviour;
   it only makes suspension easier to reach, so this needs an answer soon.
4. **Ready (docs drift).** *Idempotency keys are documented but not built.*
   DESIGN.md §10 "Idempotency" says create endpoints accept an
   `Idempotency-Key` header; no code reads it. Duplicate submissions are
   covered today by rate limits, unique constraints (one live offer per
   garage, one review per booking, one accepted quote) and idempotent
   state transitions. Either build the `idempotency_keys` table (§5) or mark
   the section **Proposed**. **Done:** DESIGN.md §10 now marks it
   Proposed; build it with uploads (D-20), where a retried upload is the
   real risk.

## P2 — DESIGN.md §17 ready items

5. **Done.** *Admin screens for garages and users, with an audit log*
   (§17 item 2).
   - Backend: new `audit` module with the append-only `audit_log` table
     (additive migration); `GET /admin/audit-log`.
   - `GET /admin/garages` (search, status filter, demo included),
     `GET /admin/garages/{id}`, `POST /admin/garages` (garage + owner
     account, same rules as the CLI), `POST /admin/garages/{id}/verify`,
     `POST /admin/garages/{id}/suspend`.
   - `GET /admin/users` (search, role filter), `POST /admin/users/{id}/disable`
     and `/enable` (customers and garage staff only; an admin cannot
     disable an admin account or themselves; disabling ends the user's
     sessions at the next request, as login and session checks already
     refuse inactive users).
   - Every admin action that changes something writes an audit entry: these new ones, plus the
     existing review hide/unhide, community report resolve/unhide and
     dispute resolve. The CLI's create/verify/suspend write entries with no
     actor.
   - Web: `/admin/garages`, `/admin/garages/new`, `/admin/users`,
     `/admin/audit-log` pages in the admin navigation.
6. **Done (2026-12-16).** *Garage self-management* (§17 item 3). Owner
   decision: the garage's OWNER edits description, contacts, working
   hours, services with starting prices, radius, and pauses new requests;
   name and location stay admin-only; STAFF read only. Built as
   `/api/v1/garage/{id}/profile`, `/working-hours`, `/services` and the
   workspace **Garage profile** page, all audited. Staff management stays
   CLI-only.
7. **Done (2026-12-16), list still needs D-6.** *Admin service
   categories* (§17 item 4): `/api/v1/admin/service-categories` and the
   `/admin/categories` screen add, rename, reorder, hide and show
   categories (no delete; hiding is refused while open requests use the
   category), all audited. Which categories the pilot offers still needs
   D-6.
8. ~~**Authors delete their own posts and comments**~~ **done
   2026-12-16** (owner chose: removed for everyone, kept for moderation).
9. ~~**Azerbaijani and English UI**~~ **done 2026-12-16** (`i18next`,
   `react-i18next`). Azerbaijani text needs a native-speaker review.

## P3 — test gaps and polish

10. **Done (with item 5).** Admin create-garage form: the location is
    picked on the map (approved Leaflet) or typed, with the Azerbaijan check.
11. **Done.** A Playwright journey for the admin screens
    (`e2e/journeys/admin.spec.ts`): an admin creates a garage from the web,
    sets its services and verifies it, the owner logs in, and disabling the
    owner logs them out at once.
12. **Done.** An app-level error boundary
    (`frontend/src/app/PageErrorBoundary.tsx`, reset on every navigation):
    a page that crashes on an unexpected API response now shows "This page
    could not be shown" with the navigation intact, instead of a blank page.

13. **Ready (docs drift, partly done).** DESIGN.md §14 listed eslint in
    the frontend CI job, but no eslint configuration exists. The row now
    matches reality; adding eslint itself needs its config (and possibly
    plugins) approved as new dev dependencies.
14. **Ready.** Security events beyond admin actions (failed logins,
    password changes) are not written to the audit log. Decide whether to
    record them before launch (they contain IP addresses: a privacy
    question for D-17).

## Blocked on open decisions (unchanged, DESIGN.md §16–§17)

| Work | Waits for |
|---|---|
| Photo uploads (requests, progress evidence, community) | D-20 |
| Password reset, email verification, email/SMS/push | D-4 |
| FAQ / RAG assistant | D-8 |
| Payments, refunds | D-3 |
| Premium 10-garage requests | D-18 |
| Quote/request expiry | D-9 |
| Availability calendar | D-5 |
| Deployment, backups, map tiles | D-7, D-15, D-21 |
| Terms and privacy | D-17 |
| What suspension does to live offers and bookings | D-22 (item 3) |
