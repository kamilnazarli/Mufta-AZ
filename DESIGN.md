# Mufta.az — Technical Design

| | |
|---|---|
| **Status** | Draft v0.26: accounts (§4, §11, D-11), marketplace scope, repair workflow, messaging, community and notification decisions confirmed (§1.1); garages, repair requests, quotations, bookings, reviews, in-app notifications, community, messages and the help assistant built (§5, §6, §7.6, §8, §10, §13); the rest is pending project-owner review |
| **Date** | 2026-12-13 |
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
17. [Next steps](#17-next-steps)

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

### 1.1 Owner decisions on marketplace scope (2026-12-10)

The owner asked to turn the site into a working marketplace in five
phases: (1) navigation, garage discovery and profiles, demo data;
(2) a community feed; (3) service requests and garage offers;
(4) account dashboard, reviews, notifications and messaging;
(5) hardening. Decisions taken for that work:

| Topic | Decision |
|---|---|
| Scope | Adds a **Community** feed (car questions and advice) and **in-app messaging**, beyond the original CLAUDE.md §3 list. |
| Offers | **Itemized** (labor, parts and diagnostic lines; the server computes the total) with an explanation, duration, appointment options, notes and an **estimate vs. confirmed** flag. |
| Media | **Photos now, videos later** (Phase 5). |
| Contact | **In-app messages.** A user's own phone and email are never public. **Garage contacts are hidden too** (owner decision, 2026-12-21, replacing "garages show their public business contacts"): a garage's phone, email and website reach only admins and the garage's own staff. Public cards, profiles, requests and bookings never carry them; the profile shows a blurred placeholder and a message button. |
| Request visibility | **A live board** (owner decision, 2026-12-21, replacing "the customer picks"): every garage eligible under §8 (verified, real, accepting requests, offers the category, location within its service radius) sees an `OPEN` request and can quote; garages that become eligible later see it too. A garage that quoted keeps seeing the request in every status; others lose it once it is no longer `OPEN`. |
| Cancelling | A customer can cancel a request **only before accepting an offer** (partly settles D-1). |
| Garage accounts | **An admin creates** garages and their owner accounts (CLI for now). Garages start `PENDING`; an admin verifies them (D-16, see §16). |
| Community moderation | Customers and garage staff can post. Reports go to an **admin review queue**; reported content stays visible until an admin hides it. |
| Dependencies | **Approved:** `leaflet`, `react-leaflet`, `@types/leaflet`. **Not approved:** Sonner. Toasts use Radix Toast from the existing `radix-ui` package. Pillow, boto3 and MinIO were approved on 2026-12-17 (D-20, see below); SeaweedFS replaced MinIO on 2026-12-18. |
| Photo storage (2026-12-17, D-20) | **Approved:** S3-compatible object storage through `boto3`, **SeaweedFS** in `docker-compose` for local development and CI (replaced MinIO on 2026-12-18: the MinIO community image was removed from Docker Hub), and **Pillow** for content validation, EXIF/GPS stripping and resizing. Build uploads as designed in §9. HEIC stays open (D-14). |
| Frontend linting (2026-12-17) | **Approved:** ESLint as a frontend dev dependency, with the standard Vite + React + TypeScript set (`eslint`, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`, `globals`), an `npm run lint` script and a CI step. **Approved 2026-12-18:** because `typescript-eslint` does not support TypeScript 7 yet, `typescript` is installed as Microsoft's compatibility package `@typescript/typescript6` (for ESLint only) and TypeScript 7 as `@typescript/native`, which still provides `tsc` for typecheck and build. Drop the alias once `typescript-eslint` supports TypeScript 7. |
| Country | Every map and location feature is limited to **Azerbaijan** (§8.1). |
| Phase order (2026-12-13) | **Phase 3 before Phase 2.** |
| Recipients (2026-12-13, **replaced 2026-12-21**) | Was: at most 5 garages the customer picks, 10 for premium users. Now every matching garage (row "Request visibility"); the `MAX_REQUEST_RECIPIENTS` setting and the `repair_request_recipients` table are gone. Matching garages are notified when the request is sent. |
| Booking confirmation (2026-12-13) | Accepting a quote **confirms the booking at once** (D-10). |
| Completion (2026-12-13) | The garage marks the repair **done**; the **customer confirms** it. Without an answer it **completes automatically 3 days** after the garage marked it done (D-12). |
| Disputes (2026-12-13) | Instead of confirming, the customer can **open a dispute** with a reason. It goes to an **admin queue**; the admin decides: completed, or back to repair (partly settles D-2). |
| Exact address (2026-12-13) | Shown **only to the booked garage** (D-19). |
| Editing a request (2026-12-15) | The customer can edit the **title, description and exact address** only while the request is `OPEN` and **no offer** has been sent. Car, service and location are fixed. |
| Messages (2026-12-15) | Any logged-in user can message a **verified garage**, or **another user** reached from a community post or comment. Garage staff answer as the garage. Rate-limited; either side can **block** a conversation. Phones and emails stay hidden. **No contact details in chats** (2026-12-19): in every chat, a message with a phone number, email, link, messenger handle or street address is refused and the attempt is audited (kinds only). Garage contacts are hidden as well (2026-12-21, row "Contact"). **No contact details anywhere users write for each other** (2026-12-21): community posts and comments, garage questions and answers, review comments, the garage description, repair request title and description, quote notes and lines, booking status notes, progress updates, extra-work reasons, lines and decision notes, and dispute reasons are refused the same way (`422 contact_info_not_allowed` with `details` `[{kind, text}]`). A messenger app named on its own ("write me on WhatsApp", kind `messenger`) is refused too. The request's exact address is not checked (only the booked garage sees it). Every refusal sends all active admins a `CONTACT_BLOCKED` notification (`place`, `kinds`, `sender_name`, `user_id`; never the text); only chat refusals are also audited. Filter: `app/core/contact_filter.py`; guard: `app/modules/notifications/contact_guard.py`. |
| Community posts (2026-12-15) | Title, text, a **topic** (a service category) and optionally the car's make, model and year. Text only until D-20. Comments, likes, reports; admins hide posts or comments. |
| Deleting your own community content (2026-12-16) | Authors delete their own posts and comments. Deleted content disappears for everyone (deleting a post removes its comments from view) but stays in the database for moderation: admins still see it in reports, marked "deleted by the author". Admins cannot restore it. Erasing personal data on request is a separate privacy question. |
| Garage self-management (2026-12-16) | Only the garage's **`OWNER`** edits: description, business phone, email and website (seen only by admins and the garage), working hours, services with starting prices and service radius, and the **pause new requests** switch. `STAFF` members can read the profile. **Name, address and map location stay admin-only.** Managing staff accounts stays CLI-only. While paused, customers cannot choose the garage and it cannot send new offers (eligibility, §8); offers already sent and bookings continue. |
| Suspending a garage (2026-12-16, D-22) | A suspended garage leaves search and receives no new requests. Customers can no longer accept offers it sent earlier (`409 garage_suspended`; the web client shows a note instead of the accept button). Bookings already made continue: its staff keep their logins, update progress and mark repairs done, and customers confirm or dispute as usual. Existing conversations continue in both directions; nobody can start a new conversation with it. |
| Progress and extra-work photos (2026-12-19) | Garage staff add photos to a **progress update** while the booking is not `COMPLETED`, and to an **extra-work proposal** while it is `PENDING`. They **remove** photos under the same rule; afterwards the photos are fixed evidence. Uploading a photo sends **no extra notification** (the update or proposal already did). Dispute photos are **not** part of this work. |
| Help assistant (2026-12-19, D-8) | **OpenAI** `gpt-6-luna` with embeddings (RAG) over the owner's FAQ; the `openai` package is approved; no pgvector or vector store. A chat button on every page, open to **everyone**, also without logging in: 10 questions an hour per person, 500 a day for the site. Questions are **not stored**. Articles that contradict the site or depend on open decisions stay drafts (§13). |
| Garage photos (2026-12-19) | Only the garage's **`OWNER`** adds and removes its photos, at most **10**; `STAFF` see them in the profile. The **first** (oldest) photo is the **cover** in search results. **Everyone** sees them, without logging in, while the garage is listed. An **admin can remove any** photo, with a reason kept in the audit log. Same checks as other photos (§9). **One standard (2026-12-21):** every new garage photo is centre-cropped to **3:2** and shrunk to at most **1600×1067** (never enlarged); every screen shows garage photos at 3:2. Photos uploaded earlier keep their files and are cropped on screen. |
| Notifications (2026-12-15) | In-app only (bell with unread count). Customer: new offer, booking status changes, extra work proposed, repair marked done, dispute decided. Garage: new request, offer accepted, extra work answered, repair confirmed or disputed, new review. Everyone: new message, comment on your post. |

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
| `accounts` | Users, roles, registration, login and logout, sessions, CSRF, password hashing, own profile, password reset and email verification, admin CLI (**built**) |
| `vehicles` | Customer vehicle profiles (**built**) |
| `garages` | Garage profiles, service categories and starting prices, working hours, photos, memberships, verification status, public questions and answers, saved garages, demo data and admin CLI (**built**, §5, §10) |
| `catalog` | Merged into `garages`: service categories live there, managed by admins at `/admin/categories` |
| `community` | Posts, comments, likes, reports and the admin report queue (**built**, §5, §10) |
| `messaging` | One-to-one in-app conversations with a verified garage or another user, blocking, rate limits (**built**, §5, §10) |
| `repair_requests` | Requests on a live board for matching garages, itemized quotations and their totals, the garage feed, and acceptance as a building block for bookings (**built**). The planned `quotations` module is merged here: quotes never exist without their request. |
| `matching` | Merged into `garages`: `eligible_garages` applies the §8 rules; offers are compared by price, duration, distance or rating |
| `bookings` | Booking lifecycle and status history, progress updates, additional-work proposals, completion confirmation and auto-confirmation, disputes and the admin dispute queue (**built**). The planned `tracking` and `additional_work` modules are merged here because every rule they enforce locks the booking row. Progress and extra-work photos (**built** 2026-12-19, §9). |
| `reviews` | Reviews of completed bookings |
| `media` | Photo validation and cleaning (Pillow), the `Storage` interface with its S3 adapter, `attachments` rows and `GET /attachments/{id}`. The module that owns a photo's record decides who may see it (**built** for repair request, progress, extra-work and garage photos, §5, §9). `media.upload.receive_photo` reads and checks one upload for every photo route |
| `notifications` | In-app notifications and the bell's unread count (**built**; external channels are **OPEN**, D-4) |
| `admin` | Not a module of its own: each module owns its admin use cases and `/admin/...` routes (`accounts.admin` users, `garages.admin` garages, `bookings` disputes, `community` reports) |
| `audit` | The append-only `audit_log` and `GET /admin/audit-log`; other modules call `audit.record` inside their own transaction (**built**, §5) |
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
│   ├── e2e/                      # playwright
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml            # local: postgres, seaweedfs, backend, frontend
├── .github/workflows/            # CI
├── CLAUDE.md
└── DESIGN.md
```

Each module starts with only the files it needs. Empty layers are not
created up front.

---

## 4. Roles and authorization

### Roles

Who creates which accounts was **confirmed by the owner on 2026-12-10**:

- `CUSTOMER`: a car owner who registers through the API
  (`POST /auth/register`). Registration always creates a `CUSTOMER`;
  the request cannot choose a role. It can log in only after confirming
  its email (owner decision, 2026-12-21; §11).
- `GARAGE_STAFF`: a user with one or more `garage_memberships`, created
  through the garages module (not self-registered; the onboarding
  procedure is **OPEN**, D-16). A membership role is `OWNER` or `STAFF`.
  Only `OWNER` can edit the garage profile or manage members (**Proposed**).
- `ADMIN`: a platform administrator, created only with the command-line
  tool (`python -m app.modules.accounts.cli create-admin`). Admin accounts
  cannot be self-registered.

A user has exactly one platform role. Garage access is determined by the
user's memberships.

### Enforcement

- Every protected endpoint depends on the logged-in user
  (`CurrentUserDep`) or declares a role dependency
  (`require_role(Role.ADMIN, ...)`). Roles are **not hierarchical**: an
  admin is allowed only where `ADMIN` is listed.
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
| Edit garage profile: description, contacts, hours, services and prices, radius, photos, pause new requests (**built**) | — | `OWNER` of the garage (`STAFF`: read only; others `404`) | ✅ via admin screens; name and location admin-only; photos: remove only |
| Verify / suspend garage, create a garage and its owner, set its services (**built**) | — | — | ✅ |
| Disable / enable a customer or garage-staff account (**built**) | — | — | ✅ (not admin accounts) |
| Read the audit log (**built**) | — | — | ✅ |
| Manage service categories, help articles (**built**) | — | — | ✅ |
| Use the help assistant (**built**) | ✅ (also anonymous visitors) | ✅ | ✅ |
| Browse garages and profiles (**built**) | ✅ (also anonymous visitors) | ✅ | ✅ |
| Ask a question on a garage profile (**built**) | ✅ | ✅ | ✅ |
| Answer a garage's questions (**built**) | — | ✅ members of that garage only (others get `404`) | — |
| Save garages (**built**) | ✅ own list | ✅ own list | ✅ own list |

Admins cannot accept quotations or approve additional work on a
customer's behalf. Admin powers for disputes are **OPEN**.

---

## 5. Domain model

### Conventions

- Primary keys are `UUID` (generated in the application with `uuid4`).
- Every table has `created_at` and `updated_at` as
  `timestamptz NOT NULL`, stored in UTC. Exception: `sessions` has
  `last_seen_at` instead of `updated_at`, which would duplicate it.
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
| email | varchar(254), unique, not null, `CHECK (email = lower(email))` | Login identifier (D-11, confirmed). Stored lowercase, so the plain unique constraint is case-insensitive; no `citext` extension is needed. |
| password_hash | text, not null | Argon2id |
| full_name | varchar(120), not null | |
| phone | varchar(20), nullable | E.164 format |
| role | varchar(20), not null | `CUSTOMER` \| `GARAGE_STAFF` \| `ADMIN` (`CHECK`) |
| preferred_language | varchar(2), not null | `az` \| `en` (`CHECK`), default `az` |
| is_active | bool, not null, default true | Admins can deactivate; deactivation ends all sessions on next use |
| email_verified_at | timestamptz, nullable | Set when the user opens a verification or password reset link. Admins and garage staff (created by an admin) start verified. `NULL`: unverified (2026-12-18) |

#### `sessions` (built; see §11)
| Column | Type | Notes |
|---|---|---|
| user_id | FK users, not null, indexed, `ON DELETE CASCADE` | |
| token_hash | bytea(32), unique, not null | SHA-256 of the session cookie token. The raw token is never stored. |
| csrf_token_hash | bytea(32), not null | SHA-256 of the session's CSRF token |
| created_at | timestamptz, not null | |
| last_seen_at | timestamptz, not null | For the 24-hour idle timeout; written at most every 5 minutes |
| expires_at | timestamptz, not null, `CHECK (expires_at > created_at)` | Absolute expiry: `created_at` + 7 days |

Logout, expiry and revocation delete the row; there is no `revoked_at`.

#### `account_tokens` (built 2026-12-18; see §11)
| Column | Type | Notes |
|---|---|---|
| user_id | FK users, not null, indexed, `ON DELETE CASCADE` | |
| purpose | varchar(20), not null | `PASSWORD_RESET` \| `EMAIL_VERIFICATION` (`CHECK`) |
| token_hash | bytea(32), unique, not null | SHA-256 of the emailed token. The raw token is never stored. |
| email | varchar(254), not null | The address the token was sent to; a verification token only verifies this address |
| created_at | timestamptz, not null | |
| expires_at | timestamptz, not null, `CHECK (expires_at > created_at)` | Reset: 1 hour. Verification: 24 hours. |
| used_at | timestamptz, nullable | Set when the token is used; a used token never works again |

Issuing a token deletes the user's other tokens of the same purpose, so
at most one is live per user and purpose and old rows do not pile up.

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

#### `service_categories` (built)
| Column | Type | Notes |
|---|---|---|
| code | varchar(40), unique | `CHECK` upper-case, e.g. `BRAKES` |
| name_en, name_az | varchar(80) | |
| position | smallint | Display order |
| is_active | bool | |

Seeded by the migration with 10 categories: Diagnostics, Engine, Brakes,
Suspension, Electrical, Oil & service, Tyres, Bodywork & paint, Air
conditioning, Transmission. The final pilot list is still **OPEN** (D-6);
it is data, so changing it needs no code change.

#### `garages` (built)
| Column | Type | Notes |
|---|---|---|
| slug | varchar(80), unique | URL name, `CHECK` format; made from the name with Azerbaijani letters transliterated |
| name | varchar(120), not null | |
| description | text | |
| phone, email, website | nullable | Business contacts; only admins and the garage's staff see them (2026-12-21) |
| address_line | varchar(255), not null | Azerbaijani style, e.g. "Səməd Vurğun küç. 41" |
| city | varchar(80), not null, indexed | Filter options come from the data |
| district | varchar(80) | e.g. "Nəsimi r." |
| latitude, longitude | numeric(9,6), not null | `CHECK` inside the Azerbaijan box (§8.1) |
| service_radius_km | numeric(5,1), default 15 | `CHECK` > 0; for request matching (Phase 3) |
| verification_status | varchar | `PENDING` \| `VERIFIED` \| `SUSPENDED` |
| is_demo | bool | Fictional demo garage (§14.1); never `VERIFIED` |
| is_accepting_requests | bool | Simple availability toggle the owner switches in the workspace (**built**); full availability definition **OPEN** (D-5) |

#### `garage_working_hours` (built)
`(garage_id, weekday)` primary key, weekday 0 = Monday; `opens_at`,
`closes_at` (`CHECK` closes after opens) in **Baku time**. A missing
weekday means closed. A garage with no rows has "hours not listed", and
its open-now status is `null`.

#### `garage_services` (built)
`(garage_id, service_category_id)` primary key; `price_from` bigint in
qəpik (nullable = price on request, `CHECK` ≥ 0) and `currency`
(`CHECK = 'AZN'`). Replaces the planned `garage_service_categories`.

#### `garage_photos` (built)
`garage_id`, `url`, `alt`, `position` (unique per garage). Only static
demo images: photos a real garage uploads are `attachments` with
`owner_type = GARAGE` (§9).

#### `garage_memberships` (built)
`(user_id, garage_id)` unique; `role` is `OWNER` \| `STAFF`.

#### `garage_reviews` (built, demo only for now)
`garage_id`, `rating` 1–5, `comment`, `is_demo`, `created_at`, and
either `author_id` (real review) or `author_name` (demo review), enforced
by a `CHECK`. Real reviews written in the app also carry `booking_id`
(FK bookings, **unique**: one review per booking; a `CHECK` keeps demo
reviews without one). They follow the `reviews` rules below (§7.6). This
table is the `reviews` table of the original draft; no separate table was
created. Admins hide a review with `hidden_at`, `hidden_by_id` and
`hidden_reason` (CHECK: all set or none); a hidden review leaves the
garage's rating and public lists, and its author sees a note.

#### `garage_questions` (built)
`garage_id`, `author_id`, `question` (5–1000 characters), and `answer`
(≤ 2000), `answered_by`, `answered_at`, which are set together (`CHECK`).
Public output shows the author's display name ("Aysel M."), never an email.

#### `saved_garages` (built)
`(user_id, garage_id)` primary key, `created_at`. Saving twice is a no-op.

#### `repair_requests` (built)
| Column | Type | Notes |
|---|---|---|
| customer_id | FK users, indexed | |
| vehicle_id | FK vehicles | Must belong to `customer_id` (service check) |
| service_category_id | FK service_categories | |
| title | varchar(120) | |
| symptoms | text, not null | |
| latitude, longitude | numeric(9,6) | Where the car is or where the customer wants service |
| district | varchar(80) | Coarse location shown to garages before booking |
| address_details | text, nullable | Exact address. Shown only to the booked garage (**decided 2026-12-13**). |
| status | varchar | See §6.1 |
| cancelled_at | timestamptz, nullable | Set exactly when `status = 'CANCELLED'` (CHECK) |

A `CHECK` keeps the location inside Azerbaijan (§8.1). Quote expiry is
not built (D-9).

#### `repair_request_recipients` (dropped 2026-12-21)
Held the garages the customer chose. Removed with the live board
(migration `8d2f4b6a1c90`): which garages see a request is computed from
§8 eligibility and the garage's own quotes, not stored.

#### `quotations` (built)
| Column | Type | Notes |
|---|---|---|
| repair_request_id | FK, indexed | |
| garage_id | FK | |
| submitted_by | FK users | |
| status | varchar | See §6.2 |
| labor_total, parts_total, diagnostic_total, total | bigint (qəpik) | **Computed by the server** from items |
| currency | char(3) | `AZN` |
| price_type | varchar | `ESTIMATE` \| `CONFIRMED` (owner decision 2026-12-10) |
| estimated_duration_hours | integer, `CHECK > 0` | |
| notes | text | |
| appointment_options | timestamptz[] | Up to 3 start times the garage offers, within 60 days; the customer picks one on acceptance |
| decided_at | timestamptz, nullable | When it was accepted, not selected or withdrawn |

Quote validity (`valid_until`) is not built (D-9).

Constraints:
- `UNIQUE (repair_request_id, garage_id) WHERE status IN ('SUBMITTED','ACCEPTED')`:
  at most one live quote per garage per request (partial unique index).
- `UNIQUE (repair_request_id) WHERE status = 'ACCEPTED'`: **at most one
  accepted quote per request** (partial unique index).
- `CHECK (total = labor_total + parts_total + diagnostic_total)`.
- `CHECK` that each total is `>= 0` and `total > 0`.

#### `quotation_items` (built)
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

#### `bookings` (built)
| Column | Type | Notes |
|---|---|---|
| repair_request_id | FK, **unique** | One booking per request |
| quotation_id | FK, **unique** | |
| customer_id, garage_id | FK, indexed | Denormalized for authorization queries |
| status | varchar | See §6.3 |
| scheduled_for | timestamptz, nullable | The appointment the customer picked from the quote's options. A full calendar is **OPEN** (D-5) |
| done_marked_at | timestamptz, nullable | When the garage last marked the repair done; starts the 3-day auto-confirm clock |
| completed_at | timestamptz, nullable | |
| completion_source | varchar, nullable | `CUSTOMER` \| `AUTO` \| `ADMIN`; set exactly when `COMPLETED` (CHECK) |

The agreed price is **derived**, not stored: the accepted quotation's
`total` plus the sum of `APPROVED` additional-work proposals.

#### `booking_status_events` (append-only, built)
`booking_id`, `from_status`, `to_status`, `actor_id`, `actor_role`
(`GARAGE` \| `CUSTOMER` \| `ADMIN` \| `SYSTEM`; `actor_id` is NULL
exactly for `SYSTEM`), `note`, `created_at`. Rows are written in the same transaction as every status
change. The application never updates or deletes them.

#### `progress_updates` (built)
`booking_id`, `author_id`, `message` (text), `created_at`. Photos attach
via `attachments` (`owner_type = PROGRESS_UPDATE`, §9).

#### `additional_work_proposals` (built)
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
shape as `quotation_items` but only `LABOR` and `PART` kinds.

#### `booking_disputes` (built)
`booking_id`, `raised_by`, `reason`, `status` (`OPEN` \| `RESOLVED`),
`resolution` (`COMPLETED` \| `BACK_TO_REPAIR`), `resolved_by`,
`resolved_at`, `resolution_note`, `created_at`. A partial unique index
allows one `OPEN` dispute per booking; CHECKs keep the resolution fields
set exactly when `RESOLVED`.

#### `reviews` (built as `garage_reviews` with `booking_id`, see above)
| Column | Type | Notes |
|---|---|---|
| booking_id | FK, **unique** | One review per booking |
| customer_id, garage_id | FK | |
| rating | smallint, `CHECK BETWEEN 1 AND 5` | |
| comment | text, nullable | |
| hidden_at, hidden_by_id, hidden_reason | nullable | Admin moderation (built) |

#### `attachments` (built)
| Column | Type | Notes |
|---|---|---|
| owner_type | varchar | `REPAIR_REQUEST`, `PROGRESS_UPDATE`, `ADDITIONAL_WORK` or `GARAGE` (a CHECK constraint lists the allowed values; the last three since 2026-12-19) |
| owner_id | uuid | Indexed together with `owner_type` |
| uploaded_by | FK users | |
| storage_key | varchar, unique | `media/{uuid4}`, never derived from the filename |
| content_type | varchar | From decoding the image, **not** from the client (CHECK: JPEG, PNG, WebP) |
| size_bytes | integer | Size after re-encoding |
| width, height | integer | After re-encoding |
| created_at | timestamptz | |

Using a polymorphic `owner_type`/`owner_id` pair avoids one join table
per owner. Authorization resolves the owner record and checks access to
it (§9).

#### `notifications` (built)
`user_id` (FK, cascade), `kind` (CHECK: `REQUEST_RECEIVED`,
`OFFER_RECEIVED`, `BOOKING_STATUS`, `PROGRESS_POSTED`,
`EXTRA_WORK_PROPOSED`, `EXTRA_WORK_DECIDED`, `REVIEW_RECEIVED`,
`MESSAGE_RECEIVED`, `POST_COMMENTED`, `CONTACT_BLOCKED` (admins only,
2026-12-21)), `payload` (jsonb: ids and names
only, no text in any language; the client writes the sentence),
`read_at`, `created_at`. A partial index serves the unread count.
Written in the same transaction as the action that causes it; the actor
is never notified of their own action. In-app only; external channels
are **OPEN** (D-4).

#### `community_posts`, `community_comments`, `community_likes`, `community_reports` (built)
- Posts: `author_id`, `author_role` (snapshot: `CUSTOMER` or
  `GARAGE_STAFF`, shown as a "Garage" badge), `category_id` (the topic),
  `title` (5–150), `body` (10–5000), optional `car_make`, `car_model`,
  `car_year`. Comments: `post_id`, `author_id`, `author_role`, `body`
  (≤ 2000). Both carry `hidden_at`, `hidden_by_id`, `hidden_reason`
  (CHECK: all set or none); hidden content is left out for everyone.
  Both carry `deleted_at`, set when the author deletes it: left out for
  everyone like hidden content, kept for the report queue.
- Likes: primary key `(post_id, user_id)`; like and unlike are idempotent.
- Reports: exactly one of `post_id` or `comment_id` (CHECK), `reason`,
  `status` (`OPEN`, `RESOLVED`), `resolution` (`HIDE`, `DISMISS`),
  `resolved_by_id`, `note`. Partial unique indexes allow one report per
  user per post or comment. Hiding resolves every open report on the
  same content.
- Rate limits per user: 5 posts and 30 comments and 20 reports per hour.
  Admins read and moderate but do not post.

#### `conversations`, `messages` (built)
- A conversation has `user_id` and exactly one of `garage_id` or
  `other_user_id` (CHECK). Two users are stored in id order (CHECK
  `user_id < other_user_id`) and partial unique indexes keep one
  conversation per user and garage and per pair of users.
- `user_read_at` and `other_read_at` drive the unread mark; the garage
  side is shared by all its staff, who answer as the garage.
- `blocked_by` (`USER` or `OTHER`) and `blocked_at` (set together): a
  blocked conversation accepts no messages from either side, and only
  the side that blocked can unblock it.
- Messages: `conversation_id`, `sender_id`, `sender_side`, `body`
  (1–2000). Neither table nor the API ever exposes phones or emails.
- Starting a conversation with a user needs a visible community post or
  comment of theirs; the user's id never comes from the client.
  Limits: 10 new conversations per hour and 30 messages per 10 minutes
  per user.

#### `kb_articles` (built)
`source_key` (unique, only for imported starter articles), `question`
(1–200), `answer` (API limit 4000), `variants` (text array, at most 10),
`status` (`DRAFT` \| `PUBLISHED` \| `ARCHIVED`), `published_at`. See §13.

#### `audit_log` (append-only, built)
`actor_id` (FK users, nullable: `NULL` for the command-line tools),
`action` (`garage.created`, `garage.verified`, `garage.suspended`,
`garage.services_set`, `garage.profile_updated`, `garage.hours_set`,
`garage.photo_added`, `garage.photo_removed`,
`garage.requests_paused`, `garage.requests_resumed`, `user.disabled`, `user.enabled`, `review.hidden`,
`review.shown`, `service_category.created`, `service_category.updated`,
`service_category.hidden`, `service_category.shown`, `community_report.resolved`,
`community_report.content_shown`, `dispute.resolved`,
`kb_article.created`, `kb_article.updated`, `kb_article.published`,
`kb_article.archived`; the database checks
the `entity.verb` format only, so a new action needs no migration),
`entity_type`, `entity_id`, `details` (jsonb: ids, old and new status, the
admin's reason or note; never passwords, tokens or personal data the
action did not need), `created_at`. Written in the same transaction as the
action, only when something changed (a repeated click writes nothing). A
trigger refuses `UPDATE` and `DELETE`. Security events beyond admin
actions (e.g. failed logins) are not recorded yet.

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
| In Repair | booking `IN_REPAIR`, `AWAITING_CONFIRMATION` or `DISPUTED` |
| Completed | booking `COMPLETED` |

Allowed transitions are defined in each module's `domain.py` as an
explicit table. Any transition not listed there is rejected with
`409 Conflict` (`invalid_state_transition`).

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

### 6.3 Booking (built; decisions 2026-12-13)

```mermaid
stateDiagram-v2
    [*] --> CONFIRMED : created on quote acceptance (D-10)
    CONFIRMED --> IN_REPAIR : garage starts work
    IN_REPAIR --> AWAITING_CONFIRMATION : garage marks done
    AWAITING_CONFIRMATION --> COMPLETED : customer confirms / 3 days pass (SYSTEM)
    AWAITING_CONFIRMATION --> DISPUTED : customer reports a problem
    DISPUTED --> COMPLETED : admin decides completed
    DISPUTED --> IN_REPAIR : admin sends back to repair
    note right of IN_REPAIR
      Cannot be marked done while an
      additional-work proposal is PENDING
    end note
```

- The transition table, with the actors allowed for each move, is
  `bookings/domain.py: TRANSITIONS`.
- **Auto-confirm (D-12):** `AUTO_CONFIRM_DAYS` (default 3) after
  `done_marked_at`, an `AWAITING_CONFIRMATION` booking becomes
  `COMPLETED` with `completion_source = 'AUTO'`. There is no background
  worker: overdue bookings are settled lazily whenever bookings are read
  or changed, and `python -m app.modules.bookings.cli complete-overdue`
  settles them all (run it on a schedule in deployed environments).
- Completing a booking closes its request (`BOOKED → CLOSED`).
- Booking cancellation and no-shows are still **OPEN** (D-1). Disputes
  at other stages, and any money consequence, are **OPEN** (D-2).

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
3. The request becomes visible to every eligible garage (§8), now and
   while it stays `OPEN` (a live board, 2026-12-21). Garages eligible
   when it is sent receive in-app notifications.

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
   to `409 quote_already_accepted`.
   A quote from a garage that is now `SUSPENDED` returns
   `409 garage_suspended` (D-22); a paused garage's quotes can still be
   accepted.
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
3. The garage cannot mark the booking done (`AWAITING_CONFIRMATION`)
   while a proposal is `PENDING`.
4. The platform cannot technically stop a garage from doing unapproved
   physical work. The design guarantees that unapproved work never
   enters the agreed price and that the approval trail is auditable.
   A customer who disagrees with the finished repair opens a dispute
   (§6.3); an admin decides. Money consequences remain **OPEN** (D-2, D-3).

### 7.6 Review (built)

A review is allowed only when `booking.status = 'COMPLETED'` and
`booking.customer_id = current_user`. The unique index on `booking_id`
allows one review per booking. A time window for reviewing and whether
reviews can be edited are **OPEN** (D-13). The draft allows neither a
window nor edits.

The use case lives in `bookings` (it locks the booking and checks its
status) and writes the row through `garages.add_booking_review`. The
review appears on the booking for the customer, the booked garage and
admins, on the garage's public reviews, and in its rating.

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

### Garage listing (built)

`GET /garages` lists `VERIFIED` garages, plus demo garages when demo data
is visible (§14.1). `PENDING` and `SUSPENDED` garages are never listed.
Filters: name search, city, service category and minimum rating. Sorts:
highest rated (default), lowest starting price, or nearest. Nearest needs
a location (`location_required` otherwise). Ties are broken by name.
Rating averages and distances are computed in SQL (haversine, no PostGIS).

### 8.1 Location rules: Azerbaijan

- One shared definition: `backend/app/core/geo.py` and
  `frontend/src/shared/map/azerbaijan.ts`. Default centre Baku
  (40.4093, 49.8671). Azerbaijan box: latitude 38.3–42.0, longitude
  44.7–50.9 (includes Nakhchivan).
- Garage coordinates must be inside the box (database `CHECK`). Search
  locations outside it get `422 location_outside_azerbaijan`. The browser
  refuses a device or map location outside it and says why.
- The box is a rectangle, so it also covers border areas of neighbouring
  countries (Tbilisi is inside it). It is a sanity check, not a border.
  Exact border polygons would need a data file (not added).
- Maps open on Baku and cannot be panned away from Azerbaijan. Map data
  is © OpenStreetMap contributors, and the attribution is always shown.
  Directions links open OpenStreetMap, not Google.
- The visitor's location stays in browser memory only. It is never
  stored, and is sent only as `lat`/`lon` query parameters to compute
  distances.
- Times use Baku time (UTC+4, no daylight saving); phone numbers use
  +994; prices are in AZN.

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
| Size limits (**Proposed**) | 10 MB per file; at most 10 files per request, progress update, proposal, or garage. |
| Processing | Re-encode to strip EXIF metadata, **especially GPS location**, and cap dimensions at 2560 px. Garage photos are also centre-cropped to 3:2, at most 1600×1067 px (§1.1). |
| Storage key | `media/{uuid4}` with no user-controlled path segments. The bucket is private. |
| Download | `GET /api/v1/attachments/{id}` checks authorization through the owning record, then returns a `302` redirect to a presigned URL valid for 5 minutes. |
| Access | Request photos: the customer, eligible garages while the request is `OPEN`, the booked garage, and admins. Progress and additional-work photos: the booking's customer, the booking's garage, and admins. Garage photos: **everyone**, without a login, while the garage is listed (verified); otherwise its members and admins. |
| Changing garage photos (owner decision 2026-12-19) | The garage's `OWNER` adds and removes them at any time; an admin removes any, giving a reason. Both are audited. The garage row lock keeps the limit of 10 exact. |
| Changing progress and extra-work photos (owner decision 2026-12-19) | Garage staff add and remove photos on a progress update while the booking is not `COMPLETED`, and on an extra-work proposal while it is `PENDING`. After that they are fixed evidence. The booking row lock serializes this with status changes and the customer's decision. |
| Changing request photos (owner decision 2026-12-18) | The customer adds and removes photos only while the request is `OPEN` and no garage has sent an offer (even a withdrawn one), the same rule as editing its text: garages never quote on a request that changes afterwards. |
| Local development | SeaweedFS (`chrislusf/seaweedfs`, S3 API on port 8333) in `docker-compose` (bucket created at start-up by `media.cli ensure-bucket`). The browser opens photo links at `S3_PUBLIC_ENDPOINT_URL` (`http://localhost:8333` locally). |

Dependencies: **Pillow** (content validation, EXIF stripping), **boto3**
(S3) and **python-multipart** (FastAPI's parser for `multipart/form-data`,
approved 2026-12-18).

> **Decided (D-20, owner, 2026-12-17).** Pillow, boto3 and MinIO are
> approved, and uploads are built as described above: S3-compatible
> private storage behind a storage interface, MinIO locally. The
> allowed types and size limits stay **Proposed** until the owner
> reviews the built feature; HEIC stays open (D-14).
>
> **Changed (owner, 2026-12-18).** SeaweedFS replaces MinIO locally
> and in CI: the MinIO community image was removed from Docker Hub.
> The application code only uses the S3 API, so nothing else changed.
>
> **Built 2026-12-18 (part a): repair request photos.** Uploads are
> refused from `Content-Length` before the body is read; images over
> 50 megapixels are refused before decoding (decompression bombs).
> Limits are settings (`MAX_UPLOAD_BYTES`, `MAX_PHOTOS_PER_REQUEST`).
>
> **Built 2026-12-19 (part b): progress and extra-work photos.** Same
> checks and limits (`MAX_PHOTOS_PER_REQUEST` also caps each progress
> update and proposal); garage uploads have their own rate limit (120 an
> hour per user). Still to build: community photos (part c, needs a new
> `owner_type`).
>
> **Built 2026-12-19 (part d): garage photos.** Same checks and limits;
> 60 uploads an hour per user. They are the only photos that open without
> a login. The file stays in the private bucket behind a 5-minute link, so
> a suspended garage's photos stop being public at once.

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
    "code": "quote_already_accepted",
    "message": "This repair request already has an accepted quotation.",
    "details": [],
    "request_id": "6f1c2e..."
  }
}
```

`code` is a stable, language-neutral `snake_case` string that the frontend
translates. `details` is always a list; for validation errors (`422`,
`validation_error`) each entry is `{"loc", "msg", "type"}`, and the
submitted value is never echoed back. `request_id` matches the
`X-Request-ID` response header.
`message` is an English fallback for debugging. Internal exception text
is never returned.

| Status | Use |
|---|---|
| 422 | Malformed input (`validation_error`) or a rule that input breaks (for example `password_too_short`) |
| 401 | Not authenticated (`not_authenticated`, `invalid_credentials`) |
| 403 | Role not allowed (`forbidden`), CSRF or Origin check failed (`csrf_failed`), account disabled (`account_disabled`) |
| 404 | Not found **or not visible to the caller** |
| 409 | State conflicts (`invalid_state_transition`, `quote_already_accepted`, `garage_suspended`, `pending_proposal_exists`) |
| 413 | File too large |
| 429 | Rate limited (`rate_limited`, with a `Retry-After` header) |

### Idempotency (**Proposed**, not built)

Not implemented yet (2026-12-16): duplicate submissions are prevented by
unique constraints (one live offer per garage and request, one review per
booking, one accepted offer per request), idempotent state transitions
and rate limits. Planned with uploads (D-20), where a retried upload is
the main risk: `POST` endpoints that create resources (repair requests,
quotations, proposals, reviews, uploads) accept an optional
`Idempotency-Key` header. If the same key is sent again with the same body, the stored
response is returned. If the key is reused with a different body, the
server returns `422`. State-transition endpoints (accept, approve,
complete) are idempotent by design, as described in §7.3.

### Endpoint groups (draft)

| Group | Endpoints |
|---|---|
| Auth (**built**) | `POST /auth/register` (204, no login until the email is confirmed), `POST /auth/login` (403 `email_not_verified`), `POST /auth/logout`, `GET /auth/me`, `POST /auth/change-password`; `POST /auth/password-reset/request` (`{email}`, always 204), `POST /auth/password-reset/confirm` (`{token, new_password}`; 422 `token_invalid`), `POST /auth/email-verification/send` (logged in; 409 `email_already_verified`), `POST /auth/email-verification/resend` (`{email}`, no login, always 204), `POST /auth/email-verification/confirm` (`{token}`; no login; safe to repeat). User responses carry `email_verified`. |
| Users (**built**) | `PATCH /users/me` (own name, phone, language) |
| Vehicles (**built**) | `GET/POST /vehicles`, `GET/PATCH/DELETE /vehicles/{id}`. `DELETE` archives the vehicle: it leaves the owner's list and new requests, and requests and bookings that used it keep showing it. Managed on the customer's **My cars** page (`/cars`). |
| Repair requests (customer, **built**) | `GET /repair-requests/eligible-garages?category_id&lat&lon`; `GET/POST /repair-requests` (POST: 10 per customer per hour); `GET /repair-requests/{id}`; `PATCH /repair-requests/{id}` (title, symptoms, address_details; only while `OPEN` and before any offer, even a withdrawn one: 409 `request_has_offers`); `POST /repair-requests/{id}/cancel`; `POST /repair-requests/{id}/photos` (multipart, one file in `file`; 201 photo; 411 `length_required`, 413 `photo_too_large`, 415 `unsupported_photo`, 422 `too_many_photos`, 409 `request_has_offers`, 503 `storage_unavailable`; 60 uploads per customer per hour) and `DELETE /repair-requests/{id}/photos/{photo_id}`, under the same rule as `PATCH`. Request responses list `photos` (id, type, size, width, height, `url`). |
| Quotations (customer, **built**) | `GET /repair-requests/{id}/quotations?sort=price\|duration\|distance\|rating`; `POST /repair-requests/{id}/quotations/{qid}/accept` (body `{appointment}`; 201 new booking, 200 on a repeat) |
| Garage feed (**built**) | `GET /garage/{garage_id}/repair-requests?status=` (`OPEN` requests the garage is eligible for now, plus every request it has quoted on), `GET /garage/{garage_id}/repair-requests/{id}` (approximate location only) |
| Quotations (garage, **built**) | `POST /garage/{garage_id}/repair-requests/{id}/quotations`, `POST /garage/{garage_id}/quotations/{qid}/withdraw`, `GET /garage/{garage_id}/quotations` (each with `request_title`; the workspace's **My offers** tab) |
| Bookings (**built**) | Customer: `GET /bookings?status&repair_request_id`, `GET /bookings/{id}`, `POST /bookings/{id}/confirm-completion`, `POST /bookings/{id}/dispute`. Garage: `GET /garage/{garage_id}/bookings`, `GET /garage/{garage_id}/bookings/{id}`, `POST /garage/{garage_id}/bookings/{id}/status` (`IN_REPAIR` or `AWAITING_CONFIRMATION`) |
| Tracking (**built**) | `POST /garage/{garage_id}/bookings/{id}/progress`; updates are returned inside the booking, each with its `photos`. `POST .../progress/{update_id}/photos` (`multipart/form-data`, one `file`) and `DELETE .../progress/{update_id}/photos/{photo_id}` until the booking is completed (`409 booking_closed`) |
| Additional work (**built**) | `POST /garage/{garage_id}/bookings/{id}/additional-work`, `POST .../{pid}/withdraw`; `POST /bookings/{id}/additional-work/{pid}/approve`, `POST .../reject`. Proposals carry `photos`; `POST .../additional-work/{pid}/photos` and `DELETE .../additional-work/{pid}/photos/{photo_id}` while the proposal is `PENDING` (`409 proposal_already_decided`) |
| Disputes (admin, **built**) | `GET /admin/disputes?status=OPEN\|RESOLVED`, `POST /admin/disputes/{id}/resolve` (`COMPLETED` or `BACK_TO_REPAIR`, with a note), `GET /admin/bookings/{id}` |
| Reviews (**built**) | `POST /bookings/{id}/review` (customer, completed booking only, once: `{rating 1–5, comment?}`, 201 with the booking; `booking_not_completed`, `review_exists`); `GET /garages/{slug}/reviews` |
| Garages (public, **built**) | `GET /service-categories`; `GET /garages` (filters `q`, `city`, `category`, `min_rating`, `sort=rating\|price\|distance`, optional `lat`/`lon`, paginated); `GET /garages/cities`; `GET /garages/{slug}` (profile; optional `lat`/`lon` adds the distance) |
| Garage questions (**built**) | `GET /garages/{slug}/questions` (public); `POST /garages/{slug}/questions` (logged in, CSRF, 10 per user per hour); `POST /garages/{slug}/questions/{id}/answer` (`GARAGE_STAFF` member of that garage) |
| Saved garages (**built**) | `GET /users/me/saved-garages`; `PUT` and `DELETE /users/me/saved-garages/{garage_id}` (idempotent); `GET /users/me/garages` (own memberships) |
| Garage profile (**built**) | `GET /garage/{garage_id}/profile` (any member; `my_role`, `can_edit`, read-only name and location); owner only (`STAFF`: 403 `owner_only`; non-members: 404): `PATCH /garage/{garage_id}/profile` (`{description?, phone?, email?, website?, is_accepting_requests?}`; only fields sent change, `null` clears; website must be `http(s)://`), `PUT /garage/{garage_id}/working-hours` (`{working_hours: [{weekday, opens_at, closes_at}]}`; a day left out is closed; `invalid_hours`, `duplicate_weekday`), `PUT /garage/{garage_id}/services` (`{services: [{category_code, starting_price}], service_radius_km}`; price an AZN string or `null` for "on request", at most 100 000; active categories only, a hidden one stays on the garage; `unknown_category`, `duplicate_category`, `invalid_radius`). Each returns the profile, is safe to repeat and is audited only when something changed. `POST /garage/{garage_id}/photos` (`multipart/form-data`, one `file`; 201 photo; `too_many_photos` and the other upload errors) and `DELETE /garage/{garage_id}/photos/{photo_id}` (204), owner only and audited; the profile lists `photos`, cover first. |
| Garage membership management | Not built: stays CLI-only (owner, 2026-12-16) |
| Attachments (**built**) | `GET /attachments/{id}`: access is checked through the owning record (§9), then `302` to a presigned link valid for 5 minutes (`Cache-Control: no-store`). Photos of listed garages need no login; for any other photo a visitor gets 401, and a logged-in user who may not see it gets 404. |
| Notifications (**built**) | `GET /notifications?unread=`, `GET /notifications/unread-count`, `POST /notifications/{id}/read` (204), `POST /notifications/read-all` (204). Only your own. |
| Community (**built**) | `GET /community/posts?category_id&q` and `GET /community/posts/{id}` (public; the post carries its first 50 comments and `comment_count`); `GET /community/posts/{id}/comments` (public, paged, oldest first); `POST /community/posts`, `POST /community/posts/{id}/comments` (customers and garage staff); `PUT` and `DELETE /community/posts/{id}/like`; `POST /community/posts/{id}/report` and `POST /community/comments/{id}/report` (201 new, 200 repeat); `DELETE /community/posts/{id}` and `DELETE /community/comments/{id}` (author only, 204, repeat is a no-op; anyone else gets 403 `not_author`) |
| Messages (**built**) | `GET /conversations`; `POST /conversations` (`{garage_id}` of a verified garage, or `{via_post_id}` / `{via_comment_id}`; 201 new, 200 existing; `cannot_message_self`); `GET /conversations/{id}` (marks read, with its new-message notifications; the latest 50 messages and `has_earlier`); `GET /conversations/{id}/messages?before={message_id}` (the 50 before that message; does not mark read); `POST /conversations/{id}/messages` (`conversation_blocked`; `422 contact_info_not_allowed` with `details` `[{kind, text}]`); `POST /conversations/{id}/block` and `/unblock` (`not_blocked_by_you`). Not your conversation: 404. |
| Moderation (admin, **built**) | `GET /admin/reviews?hidden=`, `POST /admin/reviews/{id}/hide` (`{reason}`), `POST /admin/reviews/{id}/unhide`; hidden reviews leave the garage's rating and lists. `GET /admin/community-reports?status=`, `POST /admin/community-reports/{id}/resolve` (`HIDE` or `DISMISS`, with a note; a different second decision is 409 `report_resolved`); `POST /admin/community-reports/{id}/unhide` shows the post or comment again (safe to repeat; the report keeps its decision). `DELETE /admin/community-reports/{id}` removes a report, open or decided (owner decision, 2026-12-21): the post or comment and any decision stay as they are, the audit log records `community_report.deleted` with the reason; safe to repeat (204). |
| Help assistant (**built**) | `POST /assistant/ask` (`{question, history?: [{question, answer}]}`, question 2–500 characters, at most 3 earlier turns; no login) → `{outcome, answer, sources: [{id, question, answer}]}` with outcome `ANSWERED`, `NOT_COVERED`, `CAR_PROBLEM`, `URGENT`, `SMALL_TALK`, `OFF_TOPIC`, `GIBBERISH`, `AMBIGUOUS`, `ABUSIVE`, `COMPLAINT` or `PROMPT_INJECTION`; 429 `rate_limited` / `assistant_busy`; 503 `assistant_unavailable` (§13) |
| Admin garages (**built**) | `GET /admin/garages?q&status&include_demo` (every garage, newest first; `q` matches name or slug); `POST /admin/garages` (garage + owner account: `{name, description?, phone?, email?, address_line, city, district?, latitude, longitude, owner: {email, full_name, password}}`; 201; `email_taken`, `password_too_short`, `location_outside_azerbaijan`); `GET /admin/garages/{id}` (with `category_codes`, `members` and uploaded `photos`); `POST /admin/garages/{id}/verify` (`demo_garage`); `POST /admin/garages/{id}/suspend` (`{reason}`); `PUT /admin/garages/{id}/services` (`{category_codes, service_radius_km?}`; `unknown_category`, `invalid_radius`); `POST /admin/garages/{id}/photos/{photo_id}/remove` (`{reason}`; deletes the photo for good). Verify and suspend are safe to repeat. |
| Admin users (**built**) | `GET /admin/users?q&role&active` (`q` matches email or name; includes `is_active` and `last_seen_at`); `GET /admin/users/{id}`; `POST /admin/users/{id}/disable` (`{reason}`; ends all the user's sessions) and `/enable`; both safe to repeat; admin accounts: 409 `cannot_change_admin` |
| Audit log (**built**) | `GET /admin/audit-log?entity_type&entity_id&actor_id` (admins; newest first; each entry has `actor_name`) |
| Admin service categories (**built**) | `GET /admin/service-categories` (every category, hidden ones too, by position then code, with `garage_count` and `open_request_count`); `POST /admin/service-categories` (`{code, name_en, name_az, position?}`; 201; the code is trimmed and upper-cased, must match `^[A-Z][A-Z_]*$`, and never changes; `position` defaults to the end of the list; 409 `category_code_taken`); `PATCH /admin/service-categories/{id}` (`{name_en?, name_az?, position?}`, position 0–1000); `POST /admin/service-categories/{id}/hide` (409 `category_has_open_requests` while an open request uses it) and `/show`. Hide and show are safe to repeat. A hidden category disappears from the public list, garage matching and new requests and posts; existing requests, bookings, posts and garage services keep it. There is no delete. |
| Admin help articles (**built**) | `GET /admin/kb-articles?status=` (default `PUBLISHED`); `POST /admin/kb-articles` (`{question, answer, variants?}`; 201, a draft); `PUT /admin/kb-articles/{id}`; `POST /admin/kb-articles/{id}/publish` and `/archive`, both safe to repeat |
| Admin (not built) | `/admin/bookings/{id}/history` |
| Health (**built**) | `GET /health` (liveness), `GET /health/ready` (database reachable); unauthenticated, no sensitive data |

Garage endpoints carry `garage_id` in the path because a user may belong
to several garages. Membership is checked on every call. (The built
question-answer endpoint uses the public `slug` instead, and checks
membership the same way.)

Money in responses is `{"amount": "25.50", "currency": "AZN"}`: a decimal
string, never a float.

FastAPI's generated OpenAPI spec is the reference API documentation. It
is published only in non-production environments, or behind admin
authentication (**Proposed**).

---

## 11. Authentication and security

### Authentication (confirmed and built; D-11)

Decisions confirmed by the owner on 2026-12-10: login is email + password;
sessions last at most 7 days and end after 24 hours of inactivity; a new
customer confirms their email by the emailed link before they can log in
(owner decision, 2026-12-21; it replaced "logged in straight after
registering"); registering an email that
is already used returns `email_taken` (the user-enumeration trade-off is
accepted). Password reset and email verification by emailed link were
approved and built on 2026-12-18 (below). An operator can still set a new
password with `python -m app.modules.accounts.cli set-password --email …`
(prompted twice, never an argument); it logs the account out everywhere.

- **Passwords:** hashed with **Argon2id** (`argon2-cffi` defaults).
  10–128 characters, and a short list of common passwords is refused
  (`password_too_short`, `password_too_long`, `password_too_common`).
  Hashes with outdated parameters are upgraded at the next login.
- **Sessions:** server-side, in `sessions`. Login creates a new session
  (ending the one the browser had); register creates one too. Every
  request that needs a user checks both expiries; expired sessions and
  sessions of deactivated users are deleted on their next use. Activity is
  recorded at most every 5 minutes, so the idle timeout can end a session
  up to 5 minutes early, never late.
- **Cookies:** `mufta_session` (the session token; `HttpOnly`) and
  `mufta_csrf` (the CSRF token; readable by the frontend). Both are
  `SameSite=Lax`, `Path=/`, last 7 days, and are `Secure` in every
  environment except `local` and `ci`. Token values are 32 random bytes;
  only SHA-256 hashes are stored.
- **Why not JWT:** sessions are simpler to revoke and keep tokens out of
  JavaScript. The SPA and API are served from the same site.
- **CSRF**, two layers:
  1. Every `POST`/`PUT`/`PATCH`/`DELETE` by a logged-in user must send
     `X-CSRF-Token` equal to its session's CSRF token (checked against the
     stored hash, so a token from another session fails). This is part of
     the current-user dependency, so every protected endpoint gets it.
     Logout needs it too while the session is live.
  2. An `Origin` check middleware refuses any state-changing request whose
     `Origin` header is neither the API's own origin nor in
     `ALLOWED_ORIGINS` (default `http://localhost:5173`). This protects
     login and register, which have no session yet.
- **Login errors** are generic: unknown email and wrong password both give
  `invalid_credentials` and take the same time. `account_disabled` is only
  returned to someone who gave the correct password.
- **Rate limits** (in-process, per backend instance; values **Proposed**,
  adjustable in `accounts/rate_limits.py`): 10 failed logins per email per
  15 minutes (a successful login resets it; wrong current passwords in
  change-password count too), 20 login attempts per IP per 5 minutes, and
  10 registrations per IP per hour. Behind a reverse proxy, uvicorn must
  run with `--proxy-headers` and trusted `--forwarded-allow-ips`, or every
  client shares the proxy's address.
- **Own account:** `PATCH /users/me` changes name, phone and language.
  Changing the email is not designed yet.
  `POST /auth/change-password` needs the current password and logs out the
  user's other sessions; the current one stays logged in.
- **Password reset** (built 2026-12-18): `POST /auth/password-reset/request`
  always answers 204 and emails a link only to an active account. The link
  (`{FRONTEND_BASE_URL}/reset-password#token=…`) works once, for 1 hour.
  Setting the new password ends **every** session, does not log the user
  in, and also marks the email verified. A new request replaces the older
  link.
- **Email verification** (built 2026-12-18; required since 2026-12-21):
  registration answers 204, starts no session and emails a link
  (`/verify-email#token=…`, 24 hours). Opening it needs no login. Until
  then login is refused with `403 email_not_verified`, given only after the
  right password, so it reveals nothing to someone guessing. A new link:
  `POST /auth/email-verification/resend` (`{email}`, no login, always 204,
  3 per address and 10 per IP an hour; nothing is sent for an unknown,
  disabled or confirmed account), offered on the login page after that
  error and on the "check your email" page. Someone who registered with
  another person's address cannot log in; the real owner takes it over
  with "forgot password", since a reset also confirms the email. An
  operator can confirm by hand: `python -m app.modules.accounts.cli
  confirm-email --email …`. Accounts an admin creates (admins, garage
  staff) start verified, and the 2026-12-18 migration marked existing ones
  verified. Sessions started before 2026-12-21 by unconfirmed users are not
  ended; they expire within 7 days. (Before 2026-12-21 nothing was
  blocked; the account page's banner stays for those sessions.)
- **Tokens:** 32 random bytes, only SHA-256 hashes stored (`account_tokens`).
  Every failure (unknown, used, expired, wrong purpose, disabled account)
  gives the same `token_invalid`. Tokens sit after `#` in links, so browsers
  never send them to a server or proxy log; the web client reads the token
  and removes it from the address bar.
- **Email sending:** an `EmailSender` interface (`app/core/email.py`) with
  an SMTP sender (Python's `smtplib`, STARTTLS or port 465 TLS) and a
  console sender that prints to the log, allowed only in `local` and `ci`.
  Selected by `EMAIL_BACKEND`. Emails are sent after the response (FastAPI
  background task), so timing does not reveal whether an account exists; a
  failure is logged with the email kind only. Plain text, in the user's
  language. Gmail SMTP is for testing only; the production provider is
  open (D-4). Tests use an in-memory fake.
- **Rate limits for these** (in-process, **Proposed**): reset emails 3 per
  address per hour (silently not sent above it), reset requests 10 per IP
  per hour, verification emails 3 per user per hour, token attempts 20 per
  IP per 15 minutes.
- An audit trail for account events (failed logins, password changes and
  resets) waits for the owner's decision on which personal data to keep.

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
- Frontend (**built**, owner decision 2026-12-16): `i18next` +
  `react-i18next`. The English text is the translation key
  (`t("Log in")`); `src/i18n/az.json` holds the Azerbaijani for every key
  and `src/i18n/en.json` only English plural forms. Strings kept in
  constants are marked `N_("…")` and translated where shown.
  `tests/i18n.test.tsx` fails when a string has no Azerbaijani, or when
  placeholders differ.
- Choosing the language: a logged-in user's `preferred_language`; for a
  visitor, the choice saved on the device (`localStorage`
  `mufta.language`, not a credential), then the browser's languages,
  then `az`. The **AZ | EN** switch in the header (and the mobile menu)
  changes it at once and, when logged in, saves it to the account
  (`PATCH /users/me`). Registration sends the current language. The
  `<html lang>` follows the choice.
- Dates use the interface language (`az-Latn-AZ` or `en-GB`), always in
  Baku time. Service categories show `name_az` or `name_en`.
- The Azerbaijani text was written without a native-speaker review; it
  should be reviewed before launch.
- Backend: API errors return language-neutral `code`s that the frontend
  translates. Text generated on the server (notifications, and future
  emails) is rendered in the recipient's `preferred_language`.
- Translatable reference data (service categories) has `name_az` and
  `name_en` columns. KB articles are written per language (§13).
  User-generated content (symptoms, quote notes, reviews) is not
  translated.
- Formatting: the display timezone is `Asia/Baku`, and storage is UTC.
  The built pages show prices as "25 AZN". The `₼` sign is not used
  because the site font lacks it and it rendered badly.
- User-generated content (posts, reviews, garage descriptions, demo data)
  is shown as written.
- Searching Azerbaijani text in PostgreSQL uses the `simple` text-search
  configuration, because no Azerbaijani stemmer exists. Basic
  case-folding handles the special letters (ə, ı, ö, ü, ğ, ş, ç).

---

## 13. FAQ / RAG assistant

**Built** (owner go-ahead, 2026-12-19), in the `knowledge` module. A
round button at the bottom right of **every page** opens a small chat window
(owner decision, 2026-12-19) that answers in Azerbaijani or English from
approved articles only. The conversation is kept in the browser's memory: it
survives moving between pages and is gone after a reload, a login or a logout.

### Content

- `kb_articles` (§5): one question and its approved answer, plus other
  wordings that help searching. Only admins manage articles
  (`/admin/help-articles`), and only `PUBLISHED` ones are used. A new
  article is a draft. Nothing is deleted, only archived. Every change is
  audited.
- Starter content: the owner's 41 questions, in
  `knowledge/content/faq_az.jsonl`. `import-starter` publishes the 18 that
  match what the site does. The other 23 are drafts, because they
  contradicted the site (10, with a corrected wording to review) or depend
  on open decisions: payments, prices, subscriptions, pilot numbers.

### Retrieval

Each article's question, answer and other wordings are turned into vectors
with OpenAI `text-embedding-3-large` (1024 numbers). The question is
compared with them by cosine similarity in Python, and the 5 closest
articles go to the model. There is no pgvector and no vector store: vectors
are kept in memory, keyed by the text itself, so edited or archived text is
never used. They are rebuilt after a restart, for a fraction of a cent. Move
them to PostgreSQL (needs approval) at more than about 500 articles.

PostgreSQL full-text search, the earlier proposal, was tested and dropped:
it has no Azerbaijani support and missed reworded questions. There is no
similarity threshold: the model says whether the articles answer the
question, and the server checks the result. Measured on 2026-12-19: "Can I
repair an airplane through Mufta.az?" scored 0.69 and the valid "How can I
find a mechanic?" 0.39, so no threshold separates them.

### Answering

1. The Input Guard (`knowledge/guard.py`) answers obvious junk (no letters,
   or one repeated letter) with `GIBBERISH`. It and an empty set of published
   articles ("not covered") need no call to the provider.
2. The browser sends the last 3 turns with each question, so follow-ups
   ("and when?") work. They help to find articles and to understand the
   question, but never count as a source, because a browser can change them.
   Emails, phone numbers and car plates are removed from all of it. Only
   that and the article texts are sent: no account, vehicle or booking data.
3. The model (`gpt-6-luna`) returns an outcome, an answer and the numbers of
   the articles it used. Questions and articles are marked as data, not
   instructions.
4. The server shows the model's text only for `ANSWERED`, with at least one
   valid source, when every number in the answer also appears in its
   sources, and when it is not in Cyrillic (a Russian question gets an
   Azerbaijani answer). Anything else becomes `NOT_COVERED`. This catches invented
   prices and deadlines; it cannot prove that every word is right. The API
   returns the sources (used by `evaluate`), but the chat does not show them
   (owner decision, 2026-12-19).
5. `CAR_PROBLEM` (a diagnosis or a repair cost), `URGENT` (brakes,
   steering, smoke, fuel smell), `SMALL_TALK` (greetings, thanks),
   `OFF_TOPIC` (nothing to do with Mufta.az or cars), `GIBBERISH`,
   `AMBIGUOUS` (asks back), `ABUSIVE`, `COMPLAINT` and `PROMPT_INJECTION`
   show fixed, translated texts, never the
   model's words.

### Limits, failures and privacy

- 10 questions an hour per person (account, or IP address for visitors) and
  500 a day for the whole site, in memory like the other limits.
- 15-second timeout per provider call with one retry, and at most 8
  questions at once. A failure, or a missing `OPENAI_API_KEY`, gives
  `503 assistant_unavailable` and a friendly message. The database
  connection is released first, and no other feature uses the assistant.
- Questions and answers are not stored or logged: only outcome, duration,
  token counts and error types. Requests use `store: false`; OpenAI may
  still keep API data for up to 30 days to detect abuse. The chat itself
  does not say that an AI answers or that messages go to OpenAI (owner
  decision, 2026-12-19): the privacy notice (D-17) must.
- The provider sits behind `AssistantAI` in `knowledge/ai.py`, the only file
  that knows OpenAI.

### Evaluation

`knowledge/content/eval_questions.json` holds 152 questions (at least 10
per outcome; Azerbaijani,
some misspelt, English, and follow-ups) with the expected outcome and source, including
unanswerable, dangerous and rule-breaking ones. `evaluate` runs them against
the real provider and prints every answer and, per outcome, how many were
found and how many were wrongly given (about 2 cents and 40 seconds). Run it after changing the prompt,
the model or the articles. Pytest uses a fake provider and never calls the
real one.

---

## 14. Operations and deployment

| Concern | Design |
|---|---|
| Environments | `local` (docker compose: Postgres, SeaweedFS, backend, frontend), `ci`, `staging`, `production`. A free public demo runs on Render as `staging` ([`docs/render-demo.md`](docs/render-demo.md)); production hosting is **OPEN** (D-15). |
| Images | `backend/Dockerfile` for local development. The top-level `Dockerfile` is the hosting image: the API also serves the built web client, so both share one address and the session cookie stays same-site. One process only, because rate limits are counted in memory. |
| Behind a proxy | `CLIENT_IP_HEADER` names the header with the visitor's address, for the per-IP rate limits. Unset (default): no header is trusted. |
| Configuration | Environment variables validated at startup with `pydantic-settings`. The app fails fast if any are missing. |
| Migrations | Alembic, run as a separate deploy step before new app instances start (in the Render demo at start-up: the free plan has no deploy step). Migrations use expand/contract so they stay backward-compatible. |
| CI (GitHub Actions) | Backend: ruff (lint and format), mypy, pytest against a Postgres service container and a SeaweedFS container (S3 adapter tests). Frontend: `tsc --noEmit`, ESLint (`npm run lint`, no warnings allowed), vitest, build. E2E: Playwright on every pull request and push to main; fake-API UI tests plus real-backend journeys against a Postgres service (`mufta_e2e`) and SeaweedFS (the repair journey uploads a photo and the garage opens it). |
| Health | `/health` checks the process. `/health/ready` checks the database (and storage, once it exists). |
| Observability | Structured JSON logs with a request ID. Error tracking tool: **OPEN**. |
| Backups | Daily PostgreSQL backups plus point-in-time recovery if the host supports it. Restore is tested before launch. Retention and RPO/RTO targets are **OPEN** (D-7). |
| Seed data | A CLI command creates the first admin and the service categories. No production data is ever used in tests. |
| Garage setup | On the web at `/admin/garages/new` and the garage's admin page, or with `garages.cli create-garage`, `verify-garage`, then `set-services --slug … --categories BRAKES ENGINE [--radius-km 15]`: a garage receives requests only when verified and offering the category. Both paths write the audit log. |
| Scheduled job | `python -m app.modules.bookings.cli complete-overdue` completes bookings the customer left unconfirmed for `AUTO_CONFIRM_DAYS` (also settled lazily on use). |

---

### 14.1 Demo data

- Ten fictional garages (seven in Baku, one each in Sumgait, Khirdalan and
  Ganja) with hours, prices, demo reviews and photos live in
  `backend/app/modules/garages/demo_data.py`.
- They are stored with `is_demo = true`, labelled "Demo" everywhere,
  and can never be verified. Phones use the unassigned +994 00 range and
  emails the reserved `.example` domain. Street names are real, house
  numbers invented.
- Visibility: `SHOW_DEMO_DATA` (unset = shown when `ENVIRONMENT` is
  `local` or `ci`, hidden otherwise). Production must keep them hidden or
  removed.
- Photos are generic CC0 stock photos from Wikimedia Commons
  (`frontend/public/demo/garages/CREDITS.md`), not pictures of the
  garages.
- `seed-demo` is idempotent and never overwrites a real garage;
  `remove-demo` deletes all demo garages.
- `python -m app.modules.demo.cli seed` adds ten made-up community posts
  and one finished example repair to a **local** database, through the
  normal use cases. It is refused in staging and production, because
  posts have no "Demo" label.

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
| RAG grounding and insufficient-context fallback | API tests with a fake provider; `knowledge.cli evaluate` against the real one, by hand (§13) |
| Critical user journeys (request → quote → accept → progress → complete → review) | Playwright E2E |

Tests use a dedicated PostgreSQL database. Each test runs inside a
transaction that is rolled back, or uses a truncation fixture. SQLite is
never used as a substitute, because partial indexes, `FOR UPDATE`, and
`CHECK` constraints behave differently.

---

## 16. Open decisions

Items from CLAUDE.md §9, plus decisions raised by this design. None of
these may be implemented until the owner decides them.

| ID | Decision | Impact on design | Current draft position |
|---|---|---|---|
| D-1 | Cancellation rules and windows (request, booking, no-shows) | Adds `CANCELLED` booking states and possibly fees | **Partly decided 2026-12-10:** a customer cancels a request only before accepting an offer. Booking cancellation is still open. |
| D-2 | Dispute workflow and responsibility | Adds a `DISPUTED` state and admin tools | **Partly decided 2026-12-13:** a customer disputes a repair the garage marked done; an admin decides (completed or back to repair). Disputes at other stages, and any money consequence, are still open. |
| D-3 | **Payments and refunds** (pay garage directly vs. platform integration) | `payments` module, booking payment status | Not implemented. Agreed price is derived for display only. |
| D-4 | Notification channels (email / SMS / push) and providers | `Notifier` adapters; production email provider | **Partly decided 2026-12-18:** account emails (password reset, verification) go through the `EmailSender` interface; Gmail SMTP for testing only. The free demo sends them through Brevo SMTP (2026-12-21). The production email provider, and email/SMS/push for other notifications, are still open. |
| D-5 | Availability definition and maintenance; appointment scheduling | Garage calendar, `scheduled_for` semantics | `is_accepting_requests` toggle only |
| D-6 | Final pilot repair categories | Seed data only | Admin-managed table |
| D-7 | SLAs, availability target, backup RPO/RTO | Hosting and backup configuration | Daily backups proposed |
| D-8 | LLM provider; pgvector approval; assistant log retention | Help assistant | **Decided 2026-12-19:** OpenAI `gpt-6-luna` and embeddings, no pgvector, questions not stored (§13). |
| D-9 | Quote validity and request expiry | `EXPIRED` states, scheduled job | Not designed |
| D-10 | Must the garage confirm a booking after acceptance? | Extra booking state | **Decided 2026-12-13:** no, acceptance confirms the booking. |
| D-11 | Login identifier (email vs. phone/OTP) and session approach | `accounts` module | **Decided 2026-12-10:** email + password, server-side sessions (7 days, 24 h idle). See §11. |
| D-12 | Must the customer confirm completion? | Booking states, review eligibility | **Decided 2026-12-13:** yes. The garage marks it done, the customer confirms or disputes; it completes automatically after 3 days. |
| D-13 | Review editing and time window | `reviews` rules | No edits, no window |
| D-14 | HEIC upload support | Image-processing dependency | Not supported |
| D-15 | Hosting provider / region (data residency) | Deployment, S3 provider | **Partly decided 2026-12-20:** a free demo with made-up data on Render, Neon and Cloudflare R2. Hosting for real customers is still open. |
| D-16 | Garage verification and onboarding procedure | Admin workflow, required documents | **Partly decided 2026-12-10:** an admin creates garages and their owner accounts (CLI); garages start `PENDING` and the admin sets `VERIFIED`. Required documents are still open. |
| D-17 | Legal / privacy terms; garage partner agreement | Consent records, data retention | Open |
| D-18 | Subscriptions in MVP or later? | Billing model | Excluded from MVP. The planned premium benefit (a request to 10 garages instead of 5, 2026-12-13) lapsed on 2026-12-21: every request now reaches all matching garages. |
| D-19 | Contact disclosure: exact address and phone shown to the garage only after booking | Privacy, garage UX | Yes (proposed). **Decided 2026-12-10** that a user's own phone and email are never public; contact goes through in-app messages. |
| D-20 | Photo storage and image dependencies | §9, all uploads (community, requests, progress) | **Decided** (owner, 2026-12-17; §1.1): S3-compatible storage through boto3, MinIO locally (SeaweedFS since 2026-12-18), Pillow for validation and EXIF stripping. Part (a) built 2026-12-18, part (b) 2026-12-19 (§17). |
| D-21 | Map tile provider for production | Map pages | Public OpenStreetMap tiles in development. Their usage policy does not allow heavy production traffic; choose a provider before launch. |
| D-22 | What suspending a garage does to offers already sent, bookings in progress, and its staff's logins and messages | `accept_quotation` eligibility check, booking actions, messaging | **Decided** (owner, 2026-12-16; §1.1): removed from search and new requests; offers sent earlier cannot be accepted (`409 garage_suspended`); bookings in progress continue and its staff keep their logins; existing conversations continue, new ones cannot start. |

---

## 17. Next steps

The proposed order of work after Phase 4 (2026-12-15). This is a plan,
not an approved decision: the owner can reorder it. Work listed under
"Needs a decision first" waits for the open decision named (§16) and
must not be built before it.

### Built so far

Accounts (with password reset and email verification), My cars, garages (search, profiles, questions, saved garages,
demo data), repair requests and offers, bookings with progress,
additional work, completion and disputes, reviews and their moderation,
in-app notifications, community and messages.

### Next, ready to build (no open decision needed)

1. ~~**End-to-end tests (Playwright)**~~ **Done 2026-12-16**:
   `frontend/e2e/journeys/` drives the real backend and a dedicated
   `mufta_e2e` database through register, request, offer, accept, repair
   with approved extra work, confirm and review, plus community and
   messages. CI runs them on every pull request and push to main.
2. ~~**Admin screens for garages and users**~~ **Done 2026-12-16**:
   `/admin/garages` (create with the owner account, verify, suspend,
   services), `/admin/users` (disable, enable) and `/admin/audit-log`;
   every admin action is audited (§5, §10). What suspension does to live
   offers and bookings: decided and built 2026-12-16 (D-22, §1.1).
3. ~~**Garage self-management**~~ **done 2026-12-16**: the owner edits
   the description, contacts, working hours, services with starting
   prices, radius, and pauses new requests at `/garage/{garage_id}/profile`
   (§1.1, §10). Managing staff accounts stays CLI-only.
4. ~~**Admin service categories** (`/admin/service-categories`)~~ **done
   2026-12-16**: add, rename, reorder, hide and show, audited. The pilot
   list itself still needs D-6.
5. **Phase 4 follow-ups**: ~~admins show hidden posts and comments
   again; paging for comments and long conversations~~ **done
   2026-12-16**; authors delete their own posts and comments (removed
   for everyone, kept for moderation) **done 2026-12-16**.
6. ~~**Azerbaijani and English** in the web client (§12)~~ **done
   2026-12-16** (`i18next`, `react-i18next` approved). Azerbaijani text
   needs a native-speaker review.

### Decided, ready to build (2026-12-17)

7. **Photo uploads** (D-20 decided), in four parts:
   (a) ~~storage, the `attachments` table and repair request photos~~
   **done 2026-12-18** (§5, §9, §10; SeaweedFS in `docker-compose` and CI);
   (b) ~~progress and additional-work photos~~ **done 2026-12-19** (§1.1,
   §9, §10); (c) community photos (needs a new `owner_type`: owner
   approval first); (d) ~~garage photos~~ **done 2026-12-19** (§1.1, §9, §10).
8. ~~**ESLint** for the frontend~~ **done 2026-12-18**:
   `frontend/eslint.config.js`, `npm run lint` and a CI step. Helpers
   exported from component files moved to plain modules (fast refresh);
   existing intentional effect patterns carry an
   `eslint-disable-next-line` comment with the reason.

### Needs a decision first

| Work | Waits for |
|---|---|
| Email/SMS/push notifications; production email provider (password reset and email verification are built, 2026-12-18) | **D-4** channels and provider |
| Payments, refunds, booking payment status | **D-3** |
| ~~Premium users sending a request to 10 garages~~ (lapsed 2026-12-21: requests reach all matching garages) | **D-18** subscriptions |
| Quote and request expiry | **D-9** |
| Garage availability and appointment calendar | **D-5** |
| Production deployment, backups, map tiles | **D-7**, **D-15**, **D-21** |
| Terms, privacy notice, garage partner agreement | **D-17** |

---

### Change log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-06 | Initial draft for owner review |
| 0.2 | 2026-12-10 | Owner decisions on accounts recorded (D-11, sessions, who can register, password reset deferred). Single `accounts` module replaces `auth` + `users`. Error codes are `snake_case` and `details` is a list. Health path is `/health`. Playwright lives in `frontend/e2e/`. `users`/`sessions` tables and §11 match the implementation. |
| 0.3 | 2026-12-11 | Marketplace scope decisions recorded (§1.1, D-1, D-16, D-19). New open decisions D-20 (photo storage) and D-21 (map tiles). Garages module documented as built: tables (§5), listing and Azerbaijan location rules (§8, §8.1), endpoints (§10), demo data (§14.1). Service categories moved into `garages`. Prices shown as "AZN". |
| 0.4 | 2026-12-13 | Repair workflow decisions recorded (§1.1, D-2, D-10, D-12, D-18). Built: `repair_requests` (requests, chosen recipients, quotations; the planned `quotations` and `matching` modules merged) and `bookings` (status history, progress, additional work, completion confirmation with 3-day auto-confirm, disputes; `tracking` and `additional_work` merged). §5 tables, §6.3 state machine, §7.5 and §10 endpoints match the implementation. Customer, garage and admin screens built in the web client. |
| 0.5 | 2026-12-13 | Booking reviews built (§5 `garage_reviews.booking_id`, §7.6, §10). Operator `set-password` command (§11). `app/db/models.py` registers every module's tables for sessions and Alembic, so cross-module foreign keys resolve from any entry point. Garage staff and admins get their own navigation link. |
| 0.6 | 2026-12-13 | Customer **My cars** page (add, edit, remove). §10 corrected: removing a vehicle archives it rather than being blocked. |
| 0.7 | 2026-12-15 | Owner decisions on request editing, messages, community and notifications recorded (§1.1). Built: editing a request before any offer, the garage **My offers** tab, admins hiding reviews, in-app notifications with a bell, the `community` module (posts, comments, likes, reports, admin queue) and the `messaging` module (§5 tables, §10 endpoints). |
| 0.8 | 2026-12-15 | §17 Next steps: proposed order of work after Phase 4, and the work that waits for open decisions. |
| 0.9 | 2026-12-16 | §17 item 1 done: Playwright journeys against the real backend (`frontend/e2e/journeys/`, `mufta_e2e` database, CI service container); §14 CI row updated. |
| 0.10 | 2026-12-16 | Phase 4 follow-ups: admins show hidden community content again (`/unhide`); comments and conversation threads are paged (§10). |
| 0.26 | 2026-12-21 | Confirming the email is required before logging in (§4, §11): registration no longer logs in; `403 email_not_verified`; new link without login; `confirm-email` CLI. Demo email through Brevo SMTP (§14, D-4). Admins can delete community reports (§7.6 API table). Logging in opens the home page. |
| 0.25 | 2026-12-20 | Free Render demo (§14, D-15 partly decided): hosting image that serves the web client, security headers, visitor address behind a proxy. Photos are processed one at a time and shrunk while decoding, to fit 512 MB (§9). |
| 0.24 | 2026-12-20 | Opening a chat marks its new-message notifications read (§10). Azerbaijani dates are written by the web client, because Chrome has no Azerbaijani month names (§12). Local demo content: community posts and one example repair (§14.1). |
| 0.23 | 2026-12-19 | Help assistant built (D-8 decided): `knowledge` module, `kb_articles` table, `POST /assistant/ask`, admin help articles, four audit actions (§1.1, §5, §10); §13 rewritten: embeddings instead of full-text search. |
| 0.22 | 2026-12-19 | Garage photos (§17 item 7 part (d)): owner decision recorded (§1.1); the garage's owner uploads, admins remove with a reason, public without login while the garage is listed (§9, §10); `attachments.owner_type` accepts `GARAGE` (§5); two new audit actions, `garage.photo_added` and `garage.photo_removed`. |
| 0.21 | 2026-12-19 | §17 item 7 part (b) done: photos on progress updates and extra-work proposals (§2, §5, §9, §10), `attachments.owner_type` widened by migration. Owner decision: garages add and remove these photos only while the update's booking is not completed or the proposal is pending (§1.1). |
| 0.20 | 2026-12-18 | §17 item 7 part (a) done: `media` module, `attachments` table, repair request photos (§2, §5, §9, §10, §14). Owner decisions: photos change only while the request is open with no offer; `python-multipart` approved; SeaweedFS replaces MinIO locally and in CI (the MinIO image left Docker Hub). |
| 0.19 | 2026-12-18 | Password reset and email verification built (owner approval 2026-12-18): `account_tokens` table and `users.email_verified_at` (§5), four `/auth` endpoints (§10), §11 rewritten, `EmailSender` interface with SMTP and console senders. D-4 partly decided (Gmail SMTP for testing only). |
| 0.18 | 2026-12-18 | §17 item 8 done: ESLint in the frontend and CI (§14). TypeScript 6 compatibility package installed next to TypeScript 7 for `typescript-eslint` (owner decision, §1.1). |
| 0.17 | 2026-12-17 | Owner decisions: D-20 decided (Pillow, boto3, MinIO approved; uploads as in §9) and ESLint approved for the frontend (§1.1). §17 lists both as ready to build. |
| 0.16 | 2026-12-16 | D-22 decided and built (§1.1): offers from a suspended garage cannot be accepted (`409 garage_suspended`); bookings in progress and existing conversations continue. |
| 0.15 | 2026-12-16 | §17 item 6 done: Azerbaijani (default) and English web client (§12): `i18next`/`react-i18next`, AZ \| EN switch saved to the account, locale-aware dates, category names in the chosen language. |
| 0.14 | 2026-12-16 | Owner decisions: authors delete their own community content (§1.1), D-22 partly decided. §17 item 5 done: `deleted_at` on posts and comments (§5), `DELETE` endpoints (§10), delete buttons in the web client, "deleted by the author" in the admin report queue. |
| 0.13 | 2026-12-16 | Owner decision on garage self-management recorded (§1.1, §4). §17 item 3 done: garage profile endpoints (§10), the workspace **Garage profile** page, four new audit actions (§5); admin `garage.services_set` entries now carry the garage name. |
| 0.12 | 2026-12-16 | §17 item 4 done: admin service categories API and `/admin/categories` screen; four `service_category.*` audit actions (§2, §5, §10). |
| 0.11 | 2026-12-16 | §17 item 2 done: admin garages and users screens and API, `audit` module with the append-only `audit_log` (§2, §4, §5, §10, §14). New open decision D-22 (suspension). §10 Idempotency marked **Proposed** (it was documented but never built); §14 CI row no longer lists eslint, which is not configured. |
