---
name: testing-qa
description: Mufta.az testing and QA rules using Pytest (backend), Vitest (frontend units/components) and Playwright (end-to-end). Use when writing or reviewing Mufta.az tests, test fixtures and factories, test databases, concurrency/duplicate-submission tests, authorization tests, RAG grounding evaluations, CI test jobs in GitHub Actions, or when reporting test results. Takes precedence over generic testing skills for this project.
---

# Mufta.az testing and QA

`CLAUDE.md` is the source of truth (especially §11 and §13). Tests protect
**business invariants**, not implementation details.

**Honesty rule:** never claim tests pass unless you ran them in this session
and saw the result. Report failures with their output. If tests could not be
run, say so and why (CLAUDE.md §10).

## 1. Tools (CLAUDE.md §2)

| Layer | Tool | Scope |
|---|---|---|
| Backend unit | Pytest | Domain rules, calculations, state transitions: no DB, no network |
| Backend integration | Pytest + PostgreSQL test DB | Services, repositories, constraints, locking, API routes via a test client |
| Frontend unit/component | Vitest (+ Testing Library) | Components, hooks, form validation, rendering of states |
| End-to-end | Playwright | Critical user journeys across real frontend + backend |

Do not add other test frameworks without approval. Helper libraries (e.g.
Testing Library, factory libraries, HTTP mocking) are dependencies and need a
short justification.

## 2. Required coverage (CLAUDE.md §11)

For each item, test the success path **and** the failure paths.

| Invariant | Must include |
|---|---|
| Registration, authentication, roles | Bad credentials, missing/expired auth, wrong role |
| Customer ownership of vehicles and requests | Customer A cannot read or modify customer B's data |
| Garage eligibility and request visibility | Ineligible garage cannot see or quote a request |
| Quotation itemization and totals | Server computes total; mismatched/negative/malformed lines rejected; `Decimal` precision |
| Only one accepted quotation per request | Second accept → 409; **concurrent** accepts → exactly one booking |
| Booking creation and duplicate submission | Repeated identical request returns the same booking, no duplicate |
| Repair status transitions | Every allowed transition works; every disallowed one is rejected |
| Additional-work approval | Work cannot proceed or complete while approval is pending; only the owning customer can approve; decision is audited |
| Photo/attachment access | Unauthorized users cannot list, download or guess media URLs |
| Reviews | Only after an eligible completed booking; one per booking |
| RAG grounding | Answers grounded in approved content; insufficient-context fallback (see §6) |
| Payments | Only after payment requirements are approved (CLAUDE.md §9) |

For authentication, uploads and access control, always include
unauthorized **and** malformed requests (CLAUDE.md §7).

## 3. Backend testing (Pytest)

- **Test database:** PostgreSQL only, never SQLite. Use an isolated database
  (e.g. a Docker container) built by running Alembic migrations, so
  migrations are tested too.
- **Isolation:** wrap each test in a transaction that rolls back, or truncate
  between tests. Tests must not depend on order.
- **Factories:** build test data with small factory functions or fixtures
  that create valid objects by default and let each test override only what
  matters. No shared mutable global fixtures.
- **Structure:** Arrange / Act / Assert. One behaviour per test. Descriptive
  names, e.g. `test_garage_cannot_quote_request_it_is_not_eligible_for`.
- **API tests:** call routes through the FastAPI test client and assert
  status code **and** error `code` from the error envelope, not just the message.
- **External services:** replace object storage, AI providers, and
  notifications with fakes at the adapter boundary. Never call real
  third-party services in automated tests.
- **Time:** inject or freeze the clock for time-dependent rules.
- **Migrations:** a test (or CI step) runs upgrade to head from empty and a
  downgrade/upgrade round trip.

### Concurrency tests

Single-session tests cannot prove locking. For "one accepted quotation" and
duplicate submissions:

- Use two separate database connections/sessions (threads or async tasks).
- Start both operations, let them race, then assert the invariant: exactly one
  accepted quotation and one booking; the loser gets the defined error or the
  existing result.
- Keep these tests deterministic: use barriers/events, not sleeps.

## 4. Frontend testing (Vitest)

- Test behaviour from the user's perspective: what renders, what the user
  can do, and what is requested. Avoid testing internal state or
  implementation details.
- Cover loading, empty, error, and success states for data-driven
  components.
- Form validation tests mirror server rules, but remember the server is
  authoritative. Also test that server validation errors are displayed.
- Mock the API at the network/client boundary, using typed fixtures that
  match the real API schemas.
- Components must not display client-computed totals as authoritative; test
  that totals shown come from the server response.

## 5. End-to-end testing (Playwright)

- Cover only critical journeys, e.g.:
  1. Customer: register → add vehicle → submit repair request.
  2. Garage: see eligible request → submit itemized quotation.
  3. Customer: compare quotations → accept one → booking confirmed.
  4. Garage: progress updates with photo → propose additional work →
     customer approves/rejects.
  5. Completion → customer review.
- Run against a dedicated test environment with seeded test data. Never
  against production.
- Use role-based, accessible locators (`getByRole`, `getByLabel`), not CSS
  selectors tied to styling.
- Each test sets up its own data (via API or seed helpers) and does not
  depend on other tests.
- No fixed waits: rely on Playwright auto-waiting and explicit expectations.
- Capture traces/screenshots on failure in CI.

## 6. RAG evaluation (CLAUDE.md §8)

RAG quality is tested **separately** from the normal test suite:

- Maintain an evaluation set of representative questions with the expected
  source documents and expected grounded answers.
- Measure retrieval (did the right approved content come back?) separately
  from answer quality (is the answer supported by that content?).
- Include questions the knowledge base cannot answer: the assistant must say
  the information is insufficient, not invent policies, prices, or guarantees.
- Include questions trying to get unapproved content or policy invention.
- Normal unit tests use a fake LLM adapter. Evaluation runs against the real
  provider are opt-in and never part of the default CI run.

## 7. CI (GitHub Actions)

- On every pull request: lint and type checks, backend unit and integration
  tests (with a PostgreSQL service container), frontend Vitest, and the
  migration check.
- Playwright runs on PRs or on a schedule, depending on runtime. Decide with
  the owner.
- CI uses test-only secrets and test data. Never production credentials.
- A failing test is fixed or explicitly reported. Never deleted or skipped to
  make CI green without the owner's agreement.

## 8. Done checklist

- [ ] Tests cover the changed behaviour, including unauthorized and malformed
      requests where relevant.
- [ ] Concurrency/duplicate cases tested with real separate sessions.
- [ ] Tests run on PostgreSQL; no production data.
- [ ] External services faked at adapter boundaries.
- [ ] All relevant suites actually run; results reported honestly with any
      failures.
