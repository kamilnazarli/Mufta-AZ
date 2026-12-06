# Mufta.az — Technical Design

| | |
|---|---|
| **Status** | Draft v0.1 — pending project-owner review |
| **Date** | 2026-12-06 |
| **Scope** | MVP / Baku pilot |
| **Related** | [`CLAUDE.md`](CLAUDE.md) (standing rules and confirmed decisions) |

> This document proposes the MVP technical design: module boundaries,
> data model, lifecycle state machines, API conventions, and security
> approach. Items marked **Proposed** are design choices awaiting owner
> approval. Items marked **OPEN** are unresolved business decisions
> (see [§16](#16-open-decisions)) and must not be implemented until they
> are decided. Nothing in this draft is an approved product decision until
> the owner signs it off (CLAUDE.md §12).
>
> Where this document and `CLAUDE.md` conflict, `CLAUDE.md` wins until
> the conflict is explicitly resolved.

---

## Contents

1. [Goals and non-goals](#1-goals-and-non-goals)
2. [Architecture overview](#2-architecture-overview)
3. [Repository layout](#3-repository-layout)
4. [Roles and authorization](#4-roles-and-authorization)
5. [Domain model](#5-domain-model)
6. [Lifecycles and state machines](#6-lifecycles-and-state-machines)
7. [Key workflows](#7-key-workflows)
8. [Garage matching](#8-garage-matching)
9. [Files and media](#9-files-and-media)
10. [API design](#10-api-design)
11. [Authentication and security](#11-authentication-and-security)
12. [Internationalization](#12-internationalization)
13. [FAQ / RAG assistant](#13-faq--rag-assistant)
14. [Operations and deployment](#14-operations-and-deployment)
15. [Testing strategy](#15-testing-strategy)
16. [Open decisions](#16-open-decisions)

---

## 1. Goals and non-goals

### Goals (MVP)

- Customers register, manage vehicles, submit repair requests (with
  optional photos), compare itemized quotations, accept one, and follow
  the repair through documented progress updates.
- Garage staff see eligible requests, submit itemized quotations, manage
  bookings, post progress updates with photos, and propose additional
  work that the customer must approve before the garage proceeds.
- Administrators manage users, garages, service categories, and FAQ
  content, and review audit and status history.
- Customers leave one review per completed booking.
- Support Azerbaijani (default) and English.
- Make consistency guarantees part of the design: one accepted quotation
  per request, server-side totals, an auditable record of approvals, and
  safe retries.

### Non-goals (MVP)

- **Payments, refunds, and cancellation fees.** These are not
  implemented until the owner decides them (CLAUDE.md §9). The design
  only reserves a module boundary for them.
- Computer-vision damage estimation, virtual part fitment, and
  AI-powered ranking.
- Native mobile apps. The MVP is a responsive web app.
- Microservices, message brokers, and separate search or vector
  infrastructure.
- Subscriptions (**OPEN**: MVP or later phase).

---

## 2. Architecture overview

A **modular monolith**: one FastAPI application, one PostgreSQL database,
and one S3-compatible bucket, served to a React + TypeScript single-page
app.

```
 ┌──────────────────────┐        HTTPS / JSON         ┌───────────────────────────────┐
 │  React + TS SPA      │ ──────────────────────────▶ │  FastAPI application          │
 │  (customer, garage,  │                             │  ┌─────────────────────────┐  │
 │   admin areas)       │ ◀── short-lived signed ───  │  │ API layer (routers,     │  │
 │  Leaflet + OSM tiles │      media URLs             │  │ Pydantic schemas, deps) │  │
 └──────────┬───────────┘                             │  ├─────────────────────────┤  │
            │ GET signed URL                          │  │ Service layer (use      │  │
            ▼                                         │  │ cases, transactions)    │  │
 ┌──────────────────────┐                             │  ├─────────────────────────┤  │
 │ S3-compatible storage│ ◀──── put / sign ────────── │  │ Domain rules            │  │
 │ (private bucket)     │                             │  ├─────────────────────────┤  │
 └──────────────────────┘                             │  │ Persistence (SQLAlchemy)│  │
                                                      │  └───────────┬─────────────┘  │
                                                      │  Infrastructure adapters:     │
                                                      │  storage, LLM, geocoding,     │
                                                      │  notifications                │
                                                      └──────────────┼────────────────┘
                                                                     ▼
                                                            ┌──────────────────┐
                                                            │   PostgreSQL     │
                                                            └──────────────────┘
```

### Layering rules

| Layer | Contains | May depend on |
|---|---|---|
| API | Routers, request/response Pydantic schemas, auth dependencies | Service layer of its own module |
| Service | Use cases and transaction boundaries | Domain, persistence, other modules' **public service interfaces**, infrastructure adapters |
| Domain | State-transition rules, total calculation, invariants (pure Python) | Nothing framework-specific |
| Persistence | SQLAlchemy models and query functions | SQLAlchemy |
| Infrastructure | Adapters behind small interfaces (`ObjectStorage`, `LLMClient`, `Notifier`, `Geocoder`) | External SDKs |

**Cross-module rule:** a module imports another module only through that
module's `service.py` (functions) and its public schemas. It never
imports another module's repositories or ORM models for queries. Database
foreign keys between modules' tables are allowed.

### Modules

| Module | Responsibility |
|---|---|
| `auth` | Registration, login and logout, sessions, password hashing |
| `users` | User profile, roles, preferred language |
| `vehicles` | Customer vehicle profiles |
| `garages` | Garage profiles, memberships, service categories, location, verification status |
| `catalog` | Service categories (admin-managed) |
| `repair_requests` | Request creation and its lifecycle |
| `matching` | Eligibility and rule-based ranking of garages for a request |
| `quotations` | Itemized quotes, totals, acceptance |
| `bookings` | Booking lifecycle and status history |
| `tracking` | Progress updates and evidence photos |
| `additional_work` | Proposals for extra work and customer decisions |
| `reviews` | Reviews of completed bookings |
| `media` | Upload validation, storage, authorized access |
| `notifications` | In-app notifications (external channels are **OPEN**) |
| `admin` | Admin operations and the audit log |
| `knowledge` | KB articles, retrieval, RAG assistant |
| `payments` | **Reserved boundary only. Not implemented in the MVP.** |

---

## 3. Repository layout

**Proposed:**

```
/
├── backend/
│   ├── app/
│   │   ├── main.py               # app factory, router registration
│   │   ├── core/                 # config (env), logging, errors, security utils
│   │   ├── db/                   # engine, session, base model, mixins
│   │   ├── infrastructure/       # storage, llm, geocoding, notifier adapters
│   │   └── modules/
│   │       └── <module>/
│   │           ├── api.py        # FastAPI router
│   │           ├── schemas.py    # Pydantic request/response models
│   │           ├── service.py    # use cases (public interface of the module)
│   │           ├── domain.py     # pure business rules (if needed)
│   │           ├── models.py     # SQLAlchemy models
│   │           └── repository.py # queries
│   ├── alembic/                  # migrations
│   ├── tests/                    # pytest (unit + integration against test Postgres)
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── app/                  # routing, providers, layout
│   │   ├── features/             # customer/, garage/, admin/, assistant/
│   │   ├── shared/               # api client, ui components, hooks
│   │   └── i18n/                 # az.json, en.json
│   ├── tests/                    # vitest
│   ├── package.json
│   └── Dockerfile
├── e2e/                          # playwright
├── docker-compose.yml            # local: postgres, minio, backend, frontend
├── .github/workflows/            # CI
├── CLAUDE.md
└── DESIGN.md
```

Each module starts with only the files it needs. Empty layers are not
created up front.

---

## 4. Roles and authorization

### Roles

- `CUSTOMER`: a self-registered car owner.
- `GARAGE_STAFF`: a user with one or more `garage_memberships`. A
  membership role is `OWNER` or `STAFF`. Only `OWNER` can edit the
  garage profile or manage members (**Proposed**).
- `ADMIN`: a platform administrator, created only by another admin or
  by a seed/CLI command. Admin accounts cannot be self-registered.

A user has exactly one platform role. Garage access is determined by the
user's memberships.

### Enforcement

- Every protected endpoint declares a role dependency
  (`require_role(...)`).
- Ownership is checked in the **service layer** against the loaded record
  (for example, `request.customer_id == current_user.id`, or the garage
  membership for `booking.garage_id`). The API layer alone is not
  trusted.
- A resource that exists but that the caller may not see returns `404`,
  not `403`, so IDs cannot be probed. Role mismatches on a whole
  endpoint return `403`.

### Permission matrix (MVP)

| Action | Customer | Garage staff | Admin |
|---|---|---|---|
| Manage own vehicles | ✅ own | — | read |
| Create / view repair request | ✅ own | view if eligible (§8) | read all |
| Submit / withdraw quotation | — | ✅ for own garage, eligible request | read all |
| Accept quotation | ✅ own request | — | — |
| Update booking status / post progress | view own | ✅ own garage | read all |
| Propose additional work | — | ✅ own garage booking | read all |
| Approve / reject additional work | ✅ own booking | — | — |
| Write review | ✅ own completed booking | read own garage | hide/unhide |
| Edit garage profile | — | `OWNER` of garage | ✅ |
| Verify / suspend garage | — | — | ✅ |
| Manage service categories, KB articles | — | — | ✅ |
| Use FAQ assistant | ✅ | ✅ | ✅ |

Admins cannot accept quotations or approve additional work on a
customer's behalf. Admin powers for disputes are **OPEN**.

---

## 5. Domain model

### Conventions

- Primary keys are `UUID` (generated in the application with `uuid4`).
- Every table has `created_at` and `updated_at` as
  `timestamptz NOT NULL`, stored in UTC.
- Money is stored as `BIGINT` **minor units** (qəpik, where
  1 AZN = 100 qəpik), with a `currency CHAR(3) NOT NULL DEFAULT 'AZN'`
  and a `CHECK (currency = 'AZN')` for the pilot. No floats are used for
  money.
- Enums are stored as `VARCHAR` with a `CHECK` constraint rather than
  native PostgreSQL `ENUM` types, which keeps Alembic migrations simple.
- Soft deletion is not used by default. Records that matter for history
  (quotes, bookings, approvals) are never deleted, only transitioned.

### Entity relationship overview

```mermaid
erDiagram
    USER ||--o{ VEHICLE : owns
    USER ||--o{ GARAGE_MEMBERSHIP : has
    GARAGE ||--o{ GARAGE_MEMBERSHIP : has
    GARAGE }o--o{ SERVICE_CATEGORY : offers
    USER ||--o{ REPAIR_REQUEST : submits
    VEHICLE ||--o{ REPAIR_REQUEST : for
    SERVICE_CATEGORY ||--o{ REPAIR_REQUEST : categorizes
    REPAIR_REQUEST ||--o{ QUOTATION : receives
    GARAGE ||--o{ QUOTATION : submits
    QUOTATION ||--|{ QUOTATION_ITEM : contains
    REPAIR_REQUEST ||--o| BOOKING : results_in
    QUOTATION ||--o| BOOKING : accepted_as
    BOOKING ||--o{ BOOKING_STATUS_EVENT : logs
    BOOKING ||--o{ PROGRESS_UPDATE : has
    BOOKING ||--o{ ADDITIONAL_WORK_PROPOSAL : has
    ADDITIONAL_WORK_PROPOSAL ||--|{ ADDITIONAL_WORK_ITEM : contains
    BOOKING ||--o| REVIEW : reviewed_by
    ATTACHMENT }o--|| USER : uploaded_by
```

### Tables

Field lists show the key columns. Timestamps and IDs follow the
conventions above.

#### `users`
| Column | Type | Notes |
|---|---|---|
| email | citext, unique, not null | Login identifier (**Proposed**; see §16 D-11) |
| password_hash | text, not null | Argon2id |
| full_name | varchar(120) | |
| phone | varchar(20), nullable | E.164 format |
| role | varchar | `CUSTOMER` \| `GARAGE_STAFF` \| `ADMIN` |
| preferred_language | varchar(2) | `az` \| `en`, default `az` |
| is_active | bool | Admins can deactivate |

`citext` is a standard PostgreSQL contrib extension, enabled by a
migration. If it is not wanted, use `lower(email)` with a unique index
instead.

#### `sessions` (**Proposed**; see §11)
| Column | Type | Notes |
|---|---|---|
| user_id | FK users | |
| token_hash | bytea, unique | SHA-256 of the opaque token. The raw token is never stored. |
| expires_at | timestamptz | |
| revoked_at | timestamptz, nullable | |

#### `vehicles`
| Column | Type | Notes |
|---|---|---|
| owner_id | FK users, not null, indexed | |
| make, model | varchar(60), not null | |
| year | smallint | `CHECK (year >= 1950)` in the database. The upper bound (current year + 1) is validated in the app. |
| fuel_type | varchar, nullable | `PETROL` \| `DIESEL` \| `HYBRID` \| `ELECTRIC` \| `LPG` \| `OTHER` |
| transmission | varchar, nullable | `MANUAL` \| `AUTOMATIC` \| `OTHER` |
| plate_number | varchar(15), nullable | Optional; collected only if needed |
| vin | varchar(17), nullable | Optional |

#### `service_categories`
| Column | Type | Notes |
|---|---|---|
| code | varchar(40), unique | e.g. `BRAKES` |
| name_az, name_en | varchar(120) | |
| is_active | bool | |

The final category list for the pilot is **OPEN** (D-6). Admins manage
it as data, so no code change is needed when it changes.

#### `garages`
| Column | Type | Notes |
|---|---|---|
| name | varchar(120), not null | |
| description | text | |
| phone | varchar(20) | |
| address_line | varchar(255) | |
| district | varchar(80) | Baku district, used for the coarse location shown to customers |
| latitude, longitude | numeric(9,6), not null | `CHECK` within valid ranges |
| service_radius_km | numeric(5,1), not null, default 15 | **Proposed** default |
| verification_status | varchar | `PENDING` \| `VERIFIED` \| `SUSPENDED` |
| is_accepting_requests | bool | Simple availability toggle; full definition **OPEN** (D-5) |

#### `garage_memberships`
`(user_id, garage_id)` unique; `role` is `OWNER` \| `STAFF`.

#### `garage_service_categories`
`(garage_id, service_category_id)` composite primary key.

#### `repair_requests`
| Column | Type | Notes |
|---|---|---|
| customer_id | FK users, indexed | |
| vehicle_id | FK vehicles | Must belong to `customer_id` (service check) |
| service_category_id | FK service_categories | |
| title | varchar(120) | |
| symptoms | text, not null | |
| latitude, longitude | numeric(9,6) | Where the car is or where the customer wants service |
| district | varchar(80) | Coarse location shown to garages before booking |
| address_details | text, nullable | Exact address. Shown to the garage **only after booking** (**Proposed**). |
| status | varchar | See §6.1 |
| quote_deadline_at | timestamptz, nullable | Quote expiry rules are **OPEN** (D-9) |

Index: `(status, service_category_id)` for the garage feed.

#### `quotations`
| Column | Type | Notes |
|---|---|---|
| repair_request_id | FK, indexed | |
| garage_id | FK | |
| submitted_by | FK users | |
| status | varchar | See §6.2 |
| labor_total, parts_total, diagnostic_total, total | bigint (qəpik) | **Computed by the server** from items |
| currency | char(3) | `AZN` |
| estimated_duration_hours | integer, `CHECK > 0` | |
| notes | text | |
| valid_until | timestamptz, nullable | **OPEN** (D-9) |

Constraints:
- `UNIQUE (repair_request_id, garage_id) WHERE status IN ('SUBMITTED','ACCEPTED')`:
  at most one live quote per garage per request (partial unique index).
- `UNIQUE (repair_request_id) WHERE status = 'ACCEPTED'`: **at most one
  accepted quote per request** (partial unique index).
- `CHECK (total = labor_total + parts_total + diagnostic_total)`.
- `CHECK` that each total is `>= 0`.

#### `quotation_items`
| Column | Type | Notes |
|---|---|---|
| quotation_id | FK, cascade | |
| kind | varchar | `LABOR` \| `PART` \| `DIAGNOSTIC` |
| description | varchar(255) | |
| quantity | numeric(10,2), `CHECK > 0` | |
| unit_price | bigint, `CHECK >= 0` | qəpik |
| line_total | bigint | Server-computed: `round_half_up(quantity × unit_price)` |

Quotes are **immutable once submitted**. To change a quote, the garage
withdraws it and submits a new one. This keeps what the customer compared
auditable.

#### `bookings`
| Column | Type | Notes |
|---|---|---|
| repair_request_id | FK, **unique** | One booking per request |
| quotation_id | FK, **unique** | |
| customer_id, garage_id | FK, indexed | Denormalized for authorization queries |
| status | varchar | See §6.3 |
| scheduled_for | timestamptz, nullable | Scheduling and availability are **OPEN** (D-5) |
| completed_at | timestamptz, nullable | |

The agreed price is **derived**, not stored: the accepted quotation's
`total` plus the sum of `APPROVED` additional-work proposals.

#### `booking_status_events` (append-only)
`booking_id`, `from_status`, `to_status`, `actor_id`, `note`,
`created_at`. Rows are written in the same transaction as every status
change. The application never updates or deletes them.

#### `progress_updates`
`booking_id`, `author_id`, `message` (text), `created_at`, plus attached
photos via `attachments`.

#### `additional_work_proposals`
| Column | Type | Notes |
|---|---|---|
| booking_id | FK, indexed | |
| proposed_by | FK users | |
| reason | text, not null | |
| labor_total, parts_total, total | bigint | Server-computed from items |
| status | varchar | `PENDING` \| `APPROVED` \| `REJECTED` \| `WITHDRAWN` |
| decided_by | FK users, nullable | |
| decided_at | timestamptz, nullable | |
| decision_note | text, nullable | |

`CHECK ((status = 'PENDING') = (decided_at IS NULL))`. A withdrawal also
sets `decided_at` and `decided_by` to the garage user who withdrew it. Items live in `additional_work_items`, which has the same
shape as `quotation_items`.

#### `reviews`
| Column | Type | Notes |
|---|---|---|
| booking_id | FK, **unique** | One review per booking |
| customer_id, garage_id | FK | |
| rating | smallint, `CHECK BETWEEN 1 AND 5` | |
| comment | text, nullable | |
| is_hidden | bool | Admin moderation |

#### `attachments`
| Column | Type | Notes |
|---|---|---|
| owner_type | varchar | `REPAIR_REQUEST` \| `PROGRESS_UPDATE` \| `ADDITIONAL_WORK` |
| owner_id | uuid | |
| uploaded_by | FK users | |
| storage_key | varchar, unique | Random key, never derived from the filename |
| content_type | varchar | From sniffing, **not** from the client |
| size_bytes | integer | |
| width, height | integer, nullable | |

Using a polymorphic `owner_type`/`owner_id` pair avoids one join table
per owner. Authorization resolves the owner record and checks access to
it (§9).

#### `notifications`
`user_id`, `type`, `payload` (jsonb), `read_at`. These are in-app only.
External channels are **OPEN** (D-4).

#### `kb_articles`, `kb_chunks`
See §13.

#### `audit_log` (append-only)
`actor_id`, `action`, `entity_type`, `entity_id`, `details` (jsonb, with
no secrets or unneeded personal data), `created_at`. Written for admin
actions, garage verification changes, and security-relevant events.

#### `idempotency_keys`
`(user_id, key)` unique, plus `endpoint`, `request_hash`,
`response_status`, `response_body`, and `created_at`. Expires after
24 hours (**Proposed**). See §10.

---

## 6. Lifecycles and state machines

The product-level lifecycle in CLAUDE.md §4 (Requested → Quoted →
Booked → In Repair → Completed) is implemented by three state
machines. The **customer-facing status** is derived:

| Customer-facing | Derived from |
|---|---|
| Requested | request `OPEN`, no live quotes |
| Quoted | request `OPEN`, ≥ 1 `SUBMITTED` quote |
| Booked | booking `CONFIRMED` |
| In Repair | booking `IN_REPAIR` |
| Completed | booking `COMPLETED` |

Allowed transitions are defined in each module's `domain.py` as an
explicit table. Any transition not listed there is rejected with
`409 Conflict` (`INVALID_STATE_TRANSITION`).

### 6.1 Repair request

```mermaid
stateDiagram-v2
    [*] --> OPEN : customer submits
    OPEN --> BOOKED : customer accepts a quote
    OPEN --> CANCELLED : customer cancels (no booking yet)
    BOOKED --> CLOSED : booking completed
    note right of CANCELLED
      Cancellation after booking,
      expiry of unanswered requests:
      OPEN (D-1, D-9)
    end note
```

- The customer can edit `symptoms`, `address_details`, and photos only
  while the request is `OPEN` with no submitted quotes (**Proposed**).
- `OPEN → CANCELLED` before any booking has no money involved, so it is
  safe to implement. Every other cancellation path waits for D-1.

### 6.2 Quotation

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED : garage submits
    SUBMITTED --> WITHDRAWN : garage withdraws (request still OPEN)
    SUBMITTED --> ACCEPTED : customer accepts
    SUBMITTED --> NOT_SELECTED : another quote accepted / request cancelled
```

`EXPIRED` is added only once D-9 is decided.

### 6.3 Booking

```mermaid
stateDiagram-v2
    [*] --> CONFIRMED : created on quote acceptance
    CONFIRMED --> IN_REPAIR : garage starts work
    IN_REPAIR --> COMPLETED : garage marks complete
    note right of IN_REPAIR
      Cannot complete while an
      additional-work proposal
      is PENDING
    end note
```

- Whether the garage must also confirm the booking (for example a
  `PENDING_GARAGE_CONFIRMATION` state) is **OPEN** (D-10). The draft
  assumes that submitting a quote is the garage's commitment, so
  acceptance confirms the booking immediately.
- Booking cancellation, no-shows, and disputes are **OPEN** (D-1, D-2).
  No `CANCELLED` or `DISPUTED` states exist until they are decided.
- Customer "completion confirmation" is not modelled. Completion is set
  by the garage and is visible to the customer with evidence.
  **OPEN**: should the customer confirm completion? (D-12)

### 6.4 Additional work proposal

```mermaid
stateDiagram-v2
    [*] --> PENDING : garage proposes (booking IN_REPAIR)
    PENDING --> APPROVED : customer approves
    PENDING --> REJECTED : customer rejects
    PENDING --> WITHDRAWN : garage withdraws
```

Several proposals may exist per booking, but only **one `PENDING` at a
time** (partial unique index on `booking_id WHERE status='PENDING'`).
This keeps the customer's decision unambiguous.

---

## 7. Key workflows

### 7.1 Submit repair request

1. The customer picks one of their own vehicles and a service category,
   describes the symptoms, sets a location on the Leaflet map, and
   optionally uploads photos (§9).
2. The server validates vehicle ownership and that the category is
   active, then stores the request as `OPEN`.
3. The request becomes visible to eligible garages (§8), and they
   receive in-app notifications.

### 7.2 Submit quotation

1. The garage staff member sends items (`kind`, `description`,
   `quantity`, `unit_price`), `estimated_duration_hours`, and `notes`.
   **No totals are accepted from the client.** If the client sends
   totals, they are ignored.
2. The server re-checks that the request is `OPEN`, that the garage is
   `VERIFIED` and eligible, and that no live quote from this garage
   exists.
3. The server computes line totals and per-kind totals, then stores the
   quote as `SUBMITTED` in one transaction.

Validation (**Proposed**): 1–50 items, at least one item, and
`total > 0`.

### 7.3 Accept quotation (concurrency-critical)

All steps run in a single database transaction:

```text
BEGIN
  SELECT * FROM repair_requests WHERE id = :rid FOR UPDATE   -- serialize accepts per request
  assert request.customer_id == current_user
  assert request.status == 'OPEN'
  SELECT * FROM quotations WHERE id = :qid AND repair_request_id = :rid FOR UPDATE
  assert quote.status == 'SUBMITTED' (and not expired, once D-9 decided)
  UPDATE quotations SET status='ACCEPTED' WHERE id = :qid
  UPDATE quotations SET status='NOT_SELECTED'
         WHERE repair_request_id = :rid AND status='SUBMITTED' AND id <> :qid
  UPDATE repair_requests SET status='BOOKED'
  INSERT INTO bookings (... status='CONFIRMED')
  INSERT INTO booking_status_events (NULL -> CONFIRMED)
  INSERT notifications ...
COMMIT
```

Layers of protection:

1. The row lock (`FOR UPDATE`) serializes concurrent accepts on the same
   request.
2. The partial unique index on accepted quotes and the unique
   `bookings.repair_request_id` act as a backstop. A violation is mapped
   to `409 QUOTE_ALREADY_ACCEPTED`.
3. Retries: if the same customer re-sends the accept for the **same**
   quote after it already succeeded, the server returns `200` with the
   existing booking. This makes the operation naturally idempotent.
   Accepting a **different** quote afterwards returns `409`.

### 7.4 Progress updates

The garage posts a message, with optional photos, on a `CONFIRMED` or
`IN_REPAIR` booking. A status change (for example `IN_REPAIR`) is a
separate explicit action, logged in `booking_status_events`. A single
UI action can do both, in one API call that runs one transaction.

### 7.5 Additional work

1. The garage creates a proposal with items and a reason, plus optional
   photos. It is only allowed while the booking is `IN_REPAIR` and no
   other proposal is `PENDING`.
2. The customer is notified and approves or rejects it. The decision row
   records `decided_by`, `decided_at`, `decision_note`, and the amounts
   as they stood when decided. Amounts are immutable after submission.
3. The booking cannot transition to `COMPLETED` while a proposal is
   `PENDING`.
4. The platform cannot technically stop a garage from doing unapproved
   physical work. The design guarantees that unapproved work never
   enters the agreed price and that the approval trail is auditable.
   How disputes over this are resolved is **OPEN** (D-2).

### 7.6 Review

A review is allowed only when `booking.status = 'COMPLETED'` and
`booking.customer_id = current_user`. The unique index on `booking_id`
allows one review per booking. A time window for reviewing and whether
reviews can be edited are **OPEN** (D-13). The draft allows neither a
window nor edits.

---

## 8. Garage matching

The MVP uses **deterministic, rule-based** matching. It is not described
as AI anywhere in the UI or documentation.

### Eligibility

A garage is eligible for a request when **all** of these hold:

1. `verification_status = 'VERIFIED'` and `is_accepting_requests = true`.
2. It offers the request's `service_category_id`.
3. The great-circle (haversine) distance from the garage to the request
   location is ≤ `service_radius_km`.

Eligibility is evaluated when the garage feed is queried and checked
again when a quote is submitted. At pilot scale (tens of garages), plain
SQL with a haversine expression is enough. **PostGIS is not introduced**
without approval.

### Ranking (for the customer's quote comparison and garage listing)

The customer can sort by total price, estimated duration, distance, or
average rating. The default sort is total price ascending (**Proposed**).
Every displayed rank must be explainable with the visible fields. No
hidden scoring is used. Response-time and historical-fit signals are
added only once reliable data exists.

---

## 9. Files and media

| Aspect | Design |
|---|---|
| Upload path | The client uploads `multipart/form-data` **to the backend**. The backend validates the file and writes it to the private bucket. Validating on the server is simpler and safer than presigned uploads at pilot scale. |
| Allowed types (**Proposed**) | JPEG, PNG, WebP, detected by **content sniffing** (magic bytes plus decoding with Pillow). HEIC (common on iPhones) is **OPEN** (D-14). |
| Size limits (**Proposed**) | 10 MB per file; at most 10 files per request, progress update, or proposal. |
| Processing | Re-encode to strip EXIF metadata, **especially GPS location**, and cap dimensions at 2560 px. |
| Storage key | `media/{uuid4}` with no user-controlled path segments. The bucket is private. |
| Download | `GET /api/v1/attachments/{id}` checks authorization through the owning record, then returns a `302` redirect to a presigned URL valid for 5 minutes. |
| Access | Request photos: the customer, eligible garages while the request is `OPEN`, the booked garage, and admins. Progress and additional-work photos: the booking's customer, the booking's garage, and admins. |
| Local development | MinIO in `docker-compose`. |

New dependency: **Pillow**, for content validation and EXIF stripping.

---

## 10. API design

### Conventions

- The base path is `/api/v1`. Bodies are JSON, field names use
  `snake_case`, and timestamps are ISO 8601 in UTC.
- IDs are UUID strings.
- Money in responses is shown as `{"amount": 15000, "currency": "AZN"}`,
  where the amount is in **minor units**. The frontend formats it for
  display (`150,00 ₼`).
- Pagination uses `?limit=` (default 20, max 100) and `&offset=`. The
  response has the shape `{"items": [...], "total": n, "limit": l, "offset": o}`.
  Offset pagination is adequate at pilot scale.
- Filtering uses explicit query parameters (for example
  `?status=OPEN&category=BRAKES`). There is no generic query language.

### Error format

```json
{
  "error": {
    "code": "QUOTE_ALREADY_ACCEPTED",
    "message": "This repair request already has an accepted quotation.",
    "details": {}
  }
}
```

`code` is a stable, language-neutral string that the frontend translates.
`message` is an English fallback for debugging. Internal exception text
is never returned.

| Status | Use |
|---|---|
| 400 / 422 | Malformed input / validation errors (`details.fields`) |
| 401 | Not authenticated |
| 403 | Authenticated but the role is not allowed for this endpoint |
| 404 | Not found **or not visible to the caller** |
| 409 | State conflicts (`INVALID_STATE_TRANSITION`, `QUOTE_ALREADY_ACCEPTED`, `PENDING_PROPOSAL_EXISTS`) |
| 413 | File too large |
| 429 | Rate limited |

### Idempotency

`POST` endpoints that create resources (repair requests, quotations,
proposals, reviews, uploads) accept an optional `Idempotency-Key`
header. If the same key is sent again with the same body, the stored
response is returned. If the key is reused with a different body, the
server returns `422`. State-transition endpoints (accept, approve,
complete) are idempotent by design, as described in §7.3.

### Endpoint groups (draft)

| Group | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` |
| Vehicles | `GET/POST /vehicles`, `GET/PATCH/DELETE /vehicles/{id}` (delete is blocked if the vehicle is referenced by a request) |
| Repair requests (customer) | `GET/POST /repair-requests`, `GET/PATCH /repair-requests/{id}`, `POST /repair-requests/{id}/cancel`, `POST /repair-requests/{id}/attachments` |
| Quotations (customer) | `GET /repair-requests/{id}/quotations`, `POST /repair-requests/{id}/quotations/{qid}/accept` |
| Garage feed | `GET /garage/{garage_id}/repair-requests` (eligible, open), `GET /garage/{garage_id}/repair-requests/{id}` |
| Quotations (garage) | `POST /garage/{garage_id}/repair-requests/{id}/quotations`, `POST /garage/{garage_id}/quotations/{qid}/withdraw`, `GET /garage/{garage_id}/quotations` |
| Bookings | `GET /bookings`, `GET /bookings/{id}` (customer); `GET /garage/{garage_id}/bookings`, `POST /garage/{garage_id}/bookings/{id}/status` (garage) |
| Tracking | `GET /bookings/{id}/progress`, `POST /garage/{garage_id}/bookings/{id}/progress` |
| Additional work | `POST /garage/{garage_id}/bookings/{id}/additional-work`, `POST .../{pid}/withdraw`; `POST /bookings/{id}/additional-work/{pid}/approve`, `POST .../reject` |
| Reviews | `POST /bookings/{id}/review`, `GET /garages/{id}/reviews` |
| Garages (public) | `GET /garages/{id}` (public profile) |
| Garage management | `GET/PATCH /garage/{garage_id}/profile`, membership management (`OWNER`) |
| Attachments | `GET /attachments/{id}` |
| Notifications | `GET /notifications`, `POST /notifications/{id}/read` |
| Assistant | `POST /assistant/ask` |
| Admin | `/admin/users`, `/admin/garages` (+ `/verify`, `/suspend`), `/admin/service-categories`, `/admin/kb-articles`, `/admin/reviews/{id}/hide`, `/admin/audit-log`, `/admin/bookings/{id}/history` |
| Health | `GET /health/live`, `GET /health/ready` (unauthenticated, no sensitive data) |

Garage endpoints carry `garage_id` in the path because a user may belong
to several garages. Membership is checked on every call.

FastAPI's generated OpenAPI spec is the reference API documentation. It
is published only in non-production environments, or behind admin
authentication (**Proposed**).

---

## 11. Authentication and security

### Authentication (**Proposed**; owner to confirm, D-11)

- Users log in with email and password. Passwords are hashed with
  **Argon2id** (`argon2-cffi`). The minimum password length is 10
  characters, checked against a small common-password list.
- **Server-side sessions**: an opaque random token (32 bytes) is stored
  in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie, and only its SHA-256
  hash is stored in `sessions`. Sessions last 7 days, with a rolling
  idle timeout of 24 hours. Logout and admin deactivation revoke
  sessions immediately.
- **Why not JWT:** sessions are simpler to revoke and keep tokens out of
  JavaScript. The SPA and API are served from the same site.
- **CSRF:** `SameSite=Lax` plus a double-submit CSRF token header on
  state-changing requests.
- Login is rate-limited per IP and per account. Error messages are
  generic and do not reveal whether an email exists.
- Email verification and password reset depend on the notification
  channel decision (D-4). They are designed as follow-ups.

### Other controls

- HTTPS only in deployed environments, with the `Strict-Transport-Security`
  header, a strict `Content-Security-Policy` (allowing the OSM tile
  host), `X-Content-Type-Options`, and `Referrer-Policy`.
- CORS is limited to the frontend origin.
- Secrets come from environment variables only. A `.env.example` file is
  committed, and `.env` is git-ignored.
- Logs are structured JSON with a request ID. Passwords, tokens, cookies,
  full addresses, and phone numbers are never logged.
- The rate limiter is in-process for a single instance. It moves to a
  shared store only if the service scales horizontally, and that change
  needs approval.
- Personal data minimization: plate number and VIN are optional, and the
  customer's exact address is shown to a garage only after booking.

---

## 12. Internationalization

- Supported languages: **Azerbaijani (`az`, default)** and **English
  (`en`)**.
- Frontend: all UI strings live in `src/i18n/{az,en}.json`
  (**Proposed** library: `react-i18next`). The language is taken from the
  user's `preferred_language`, then the browser locale, then `az`.
- Backend: API errors return language-neutral `code`s that the frontend
  translates. Text generated on the server (notifications, and future
  emails) is rendered in the recipient's `preferred_language`.
- Translatable reference data (service categories) has `name_az` and
  `name_en` columns. KB articles are written per language (§13).
  User-generated content (symptoms, quote notes, reviews) is not
  translated.
- Formatting: money uses the `₼` symbol with a comma decimal separator
  for `az`. The display timezone is `Asia/Baku`, and storage is UTC.
- Searching Azerbaijani text in PostgreSQL uses the `simple` text-search
  configuration, because no Azerbaijani stemmer exists. Basic
  case-folding handles the special letters (ə, ı, ö, ü, ğ, ş, ç).

---

## 13. FAQ / RAG assistant

### Content

- `kb_articles`: `language` (`az`/`en`), `title`, `body` (Markdown),
  `status` (`DRAFT` \| `PUBLISHED` \| `ARCHIVED`), `updated_by`. Only
  admins can manage articles, and only `PUBLISHED` articles are
  retrievable.
- `kb_chunks`: published articles are split into chunks of about 500
  tokens. Each chunk has a `tsvector` column with a GIN index, and
  chunks are re-generated when an article is published.

### Retrieval (**Proposed** for MVP)

The MVP uses **PostgreSQL full-text search** (`ts_rank` over
`kb_chunks`) in the user's language. This adds no new infrastructure.
Semantic retrieval with the **pgvector** extension is a likely upgrade
once evaluation shows it is needed. It counts as new persistence
capability, so it requires owner approval (D-8).

### Answering

1. Retrieve the top-k chunks (k = 5). If no chunk passes the relevance
   threshold, return the **insufficient-information** response, which
   suggests contacting support, and do **not** call the LLM.
2. Call the LLM through the `LLMClient` adapter. The prompt instructs it
   to answer only from the supplied chunks, to cite the article IDs, and
   to say when the content does not cover the question. It must never
   state prices, guarantees, or policies that are not in the chunks.
3. The response has the shape `{answer, citations: [{article_id, title}], grounded: bool}`.
4. Calls have a 15-second timeout. Provider failures return a graceful
   fallback, and no core workflow depends on the assistant.
5. Only the question and the retrieved KB text are sent to the provider.
   No user, vehicle, or booking data is sent.
6. The assistant is rate-limited per user.

The LLM provider and the retention of assistant logs are **OPEN** (D-8).

### Evaluation

A versioned set of representative questions (in Azerbaijani and
English), each with expected source articles and expected behaviour
(answer or insufficient-information). Retrieval hit rate and grounding
checks run as a separate test suite (`pytest -m rag_eval`), not in the
default CI run.

---

## 14. Operations and deployment

| Concern | Design |
|---|---|
| Environments | `local` (docker compose: Postgres, MinIO, backend, frontend), `ci`, `staging`, `production`. The hosting provider is **OPEN** (D-15). |
| Images | Separate Docker images for the backend (uvicorn) and the frontend (static build behind nginx, or a CDN). |
| Configuration | Environment variables validated at startup with `pydantic-settings`. The app fails fast if any are missing. |
| Migrations | Alembic, run as a separate deploy step before new app instances start. Migrations use expand/contract so they stay backward-compatible. |
| CI (GitHub Actions) | Backend: ruff (lint and format), mypy, pytest against a Postgres service container. Frontend: eslint, `tsc --noEmit`, vitest, build. E2E: Playwright against the docker compose stack, run on the main branch and on pull requests that touch flows. |
| Health | `/health/live` checks the process. `/health/ready` checks the database and storage. |
| Observability | Structured JSON logs with a request ID. Error tracking tool: **OPEN**. |
| Backups | Daily PostgreSQL backups plus point-in-time recovery if the host supports it. Restore is tested before launch. Retention and RPO/RTO targets are **OPEN** (D-7). |
| Seed data | A CLI command creates the first admin and the service categories. No production data is ever used in tests. |

---

## 15. Testing strategy

| Invariant (CLAUDE.md §11) | Test level |
|---|---|
| Registration, login, role permissions, unauthorized and malformed requests | API integration (pytest + httpx, test Postgres) |
| Ownership of vehicles and requests; cross-tenant `404` | API integration |
| Garage eligibility and feed visibility | Service and integration (category, radius, verification, toggle) |
| Quote totals computed by the server; client totals ignored | Domain unit + API |
| One accepted quote per request | Integration with **concurrent accepts** (two sessions or threads); constraint backstop test |
| Booking duplicate protection / idempotent accept | Integration |
| Valid status transitions; invalid ones return `409` | Domain unit (transition table) + API |
| No completion while an additional-work proposal is pending; approval audit fields | Integration |
| Attachment access control; content-type sniffing; EXIF stripped | Integration with fixture files (including spoofed extensions) |
| Reviews only for completed bookings; one per booking | Integration |
| RAG grounding and insufficient-context fallback | Separate `rag_eval` suite; unit tests with a fake `LLMClient` |
| Critical user journeys (request → quote → accept → progress → complete → review) | Playwright E2E |

Tests use a dedicated PostgreSQL database. Each test runs inside a
transaction that is rolled back, or uses a truncation fixture. SQLite is
never used as a substitute, because partial indexes, `FOR UPDATE`, and
`citext` behave differently.

---

## 16. Open decisions

Items from CLAUDE.md §9, plus decisions raised by this design. None of
these may be implemented until the owner decides them.

| ID | Decision | Impact on design | Current draft position |
|---|---|---|---|
| D-1 | Cancellation rules and windows (request, booking, no-shows) | Adds `CANCELLED` booking states and possibly fees | Only request cancellation before booking is designed |
| D-2 | Dispute workflow and responsibility | Adds a `DISPUTED` state and admin tools | Not designed |
| D-3 | **Payments and refunds** (pay garage directly vs. platform integration) | `payments` module, booking payment status | Not implemented. Agreed price is derived for display only. |
| D-4 | Notification channels (email / SMS / push) and providers | Email verification, password reset, `Notifier` adapters | In-app notifications only |
| D-5 | Availability definition and maintenance; appointment scheduling | Garage calendar, `scheduled_for` semantics | `is_accepting_requests` toggle only |
| D-6 | Final pilot repair categories | Seed data only | Admin-managed table |
| D-7 | SLAs, availability target, backup RPO/RTO | Hosting and backup configuration | Daily backups proposed |
| D-8 | LLM provider; pgvector approval; assistant log retention | `LLMClient` implementation, retrieval | Full-text search retrieval, provider behind adapter |
| D-9 | Quote validity and request expiry | `EXPIRED` states, scheduled job | Not designed |
| D-10 | Must the garage confirm a booking after acceptance? | Extra booking state | No: acceptance confirms the booking |
| D-11 | Login identifier (email vs. phone/OTP) and session approach | `auth` module | Email + password, server-side sessions |
| D-12 | Must the customer confirm completion? | Booking states, review eligibility | No: the garage marks completion |
| D-13 | Review editing and time window | `reviews` rules | No edits, no window |
| D-14 | HEIC upload support | Image-processing dependency | Not supported |
| D-15 | Hosting provider / region (data residency) | Deployment, S3 provider | Open |
| D-16 | Garage verification and onboarding procedure | Admin workflow, required documents | Admin sets `VERIFIED` manually |
| D-17 | Legal / privacy terms; garage partner agreement | Consent records, data retention | Open |
| D-18 | Subscriptions in MVP or later? | Billing model | Excluded from MVP |
| D-19 | Contact disclosure: exact address and phone shown to the garage only after booking | Privacy, garage UX | Yes (proposed) |

---

### Change log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-06 | Initial draft for owner review |
