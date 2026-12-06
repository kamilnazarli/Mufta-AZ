---
name: api-design
description: Mufta.az REST API design rules for the FastAPI backend. Use when designing or changing Mufta.az endpoints, request/response Pydantic schemas, status codes, error format, pagination, filtering, retry/duplicate-submission behaviour, per-endpoint authorization, API versioning, or OpenAPI documentation. Takes precedence over generic API-design skills for this project.
---

# Mufta.az API design

`CLAUDE.md` is the source of truth (especially §6 and §7). `DESIGN.md` is a
draft. Its endpoint list and conventions are proposals until approved. Do not
assume exact endpoint paths, field names or enum values until the API design
is established; once established, follow it and keep docs in sync
(CLAUDE.md §6).

## 1. Fixed constraints

- A documented HTTPS JSON REST API used by the React web client.
- FastAPI with Pydantic schemas for all input and output.
- API schemas are separate from SQLAlchemy models.
- Authorization is enforced on the server for every protected operation.

## 2. Resource design

- Model resources around the domain: vehicles, repair requests, quotations,
  bookings, status updates, additional-work proposals, reviews, garages, FAQ
  content.
- Use plural nouns and nest only where ownership is strict and shallow (one
  level). Prefer top-level resources with filters over deep nesting.
- Use HTTP methods for their meaning: `GET` read (safe), `POST` create or
  perform a command, `PATCH` partial update, `PUT` full replacement (rarely
  needed), `DELETE` remove.
- Lifecycle changes (accept a quotation, approve additional work, advance a
  repair status) are explicit **command endpoints** with their own request
  schema, not a generic `PATCH` of a `status` field. This keeps transition
  rules and authorization in one place.
- Choose one naming style for JSON fields (e.g. `snake_case`) and apply it
  everywhere.

## 3. Schemas (Pydantic v2)

- Separate schemas per purpose: create input, update input, and output. Never
  reuse an output schema as input.
- Inputs: strict types, `extra="forbid"` so unknown fields are rejected,
  length limits on strings, ranges on numbers, and enums for constrained
  values.
- Money: `Decimal` in schemas, serialized as a string to avoid float
  rounding in JavaScript. Document this choice once and use it everywhere.
- Never accept fields the client must not control: totals, status,
  owner/garage IDs taken from the authenticated user, timestamps, audit
  fields. The server sets them.
- Quotation input contains the itemized lines; the server computes the total
  (CLAUDE.md §4). If a client total is accepted at all, it is only compared
  and rejected on mismatch.
- Outputs: return only fields the caller is allowed to see. Use
  role-specific output schemas where customers and garages see different data.
- Datetimes are ISO 8601 with a timezone (UTC).

## 4. Status codes

| Situation | Code |
|---|---|
| Read OK, command OK with body | 200 |
| Resource created | 201 (+ `Location` header where useful) |
| Success, no body | 204 |
| Malformed or invalid input | 422 (FastAPI default) or 400. Pick one convention |
| Not authenticated | 401 |
| Authenticated but not allowed | 403, or 404 when revealing existence would leak data (apply consistently) |
| Not found | 404 |
| State conflict (e.g. request already booked, invalid transition) | 409 |
| Payload too large (uploads) | 413 |
| Unsupported media type | 415 |
| Rate limited | 429 |
| Unexpected server error | 500 with a generic message |

## 5. Error format

Use one error envelope for every error, produced by central exception
handlers, for example:

```json
{
  "error": {
    "code": "quotation_already_accepted",
    "message": "This repair request already has an accepted quotation.",
    "details": [],
    "request_id": "..."
  }
}
```

- `code` is a stable machine-readable string that the frontend can switch on.
- `message` is safe for users. Never include stack traces, SQL, internal
  exception text, or secrets (CLAUDE.md §6).
- Validation errors list field paths in `details`.
- The exact envelope is a design decision: agree on it once, then document it.

## 6. Pagination and filtering

- All list endpoints are paginated with a default and a maximum page size.
- Choose one style for the project: cursor-based (stable under inserts; good
  for feeds) or limit/offset (simple; fine for small admin lists). Keep it
  consistent.
- Ordering is deterministic: sort by a timestamp plus a unique ID as tie-breaker.
- Filters are explicit, whitelisted query parameters (e.g. status). Never
  pass arbitrary sort/filter fields through to SQL.
- List responses include pagination metadata in one consistent shape.

## 7. Retries and duplicate submissions (CLAUDE.md §6, §7)

- Retry-sensitive commands (accept quotation, create booking, submit
  quotation, approve additional work) must be safe to repeat.
- Repeating the **same** successful command returns the existing result
  (200 with the same resource), not a duplicate and not an error.
- A **different** competing command (another quotation accepted first)
  returns 409 with a clear error code.
- The mechanism (natural unique constraints vs. an `Idempotency-Key` header
  with a stored result) is a design decision. Follow the approved design;
  implement the database side per the `database-engineering` skill.

## 8. Authorization per endpoint

- Every endpoint documents who may call it (role) and which ownership rule
  applies (e.g. "customer who owns the request", "garage eligible for the
  request", "admin").
- Enforce in the service layer; the route only supplies the authenticated
  user. Never rely on the frontend hiding buttons.
- Authentication uses server-side sessions with an `HttpOnly` session cookie
  (CLAUDE.md §2). Auth endpoints set and clear that cookie; they never return
  session IDs or tokens in response bodies. State-changing endpoints require
  CSRF protection. Exact endpoint paths follow the approved API design.
- Tests for each endpoint include unauthenticated, wrong-role, and
  wrong-owner cases (see `testing-qa`).

## 9. Files and media

- Uploads use dedicated endpoints with size limits and server-side content
  checks.
- Downloads of private media go through authorization: short-lived signed
  URLs issued only to permitted users, or an authorized proxy.
- Never expose raw bucket paths that grant access without authorization.

## 10. Versioning and change management

- Prefix the API with a version (e.g. `/api/v1`) from the start.
- Additive changes (new optional fields, new endpoints) are non-breaking.
- Removing or renaming fields, changing types, or tightening validation is
  breaking: coordinate with the frontend in the same change, or version it.
- Update the OpenAPI docs and `DESIGN.md`/API docs whenever a contract changes.

## 11. OpenAPI documentation

- Every route has a summary, tags (by module), response models, and documented
  error responses.
- Examples on schemas for the main flows (repair request, quotation, accept).
- The generated OpenAPI schema can feed typed frontend clients; keep it
  accurate.
- Docs UI exposure in production is a deployment decision. Do not expose
  admin-only details publicly.

## 12. Open decisions (CLAUDE.md §9)

Do not design endpoints that settle open questions: payments and refunds,
cancellation rules, disputes, garage onboarding/verification, notification
channels, availability. Flag and ask.

## 13. Done checklist

- [ ] Separate input/output schemas; unknown fields rejected; server-owned
      fields not accepted.
- [ ] Consistent status codes and error envelope; no internal details leaked.
- [ ] Lists paginated with deterministic ordering.
- [ ] Retry behaviour defined for commands.
- [ ] Per-endpoint authorization documented, enforced, and tested.
- [ ] OpenAPI and project docs updated.
