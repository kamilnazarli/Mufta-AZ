# Mufta.az --- Claude Code Project Instructions

> This file is the primary project-level instruction source for Claude
> Code. Read it before making changes. Keep it accurate as the project
> evolves.

## 1. Project identity

**Product:** Mufta.az\
**Product type:** Browser-based automotive service marketplace\
**Initial market:** Baku, Azerbaijan\
**Initial release:** A limited MVP/pilot\
**Architecture:** Modular monolith\
**Primary users:** Car owners, garage staff, and authorized platform
administrators.

Mufta.az connects car owners with suitable independent garages. Its core
value is helping customers find relevant repair providers, compare
transparent itemized quotations, book a garage, and follow repair
progress with documented updates.

The platform is intended to make repair pricing and progress more
transparent. It does not replace professional mechanical diagnosis.

## 2. Authoritative technology decisions

The following choices are confirmed and must be used consistently
throughout application code, configuration, documentation, tests, and
deployment files.

  Area                              Authoritative choice
  --------------------------------- ------------------------------
  Frontend                          React + TypeScript
  Frontend styling/components       Tailwind CSS + shadcn/ui
  Backend/API                       Python + FastAPI
  Authentication                    Server-side sessions (cookies)
  Operational relational database   PostgreSQL
  ORM                               SQLAlchemy
  Database migrations               Alembic
  File/object storage               S3-compatible object storage
  Maps                              Leaflet + OpenStreetMap
  Backend tests                     Pytest
  Frontend component/unit tests     Vitest
  End-to-end tests                  Playwright
  Containerization                  Docker
  CI/CD                             GitHub Actions

### Explicit database rule: PostgreSQL, not Oracle

PostgreSQL is the sole operational relational database for this project.

-   Do not introduce Oracle Database, Oracle drivers, Oracle SQL syntax,
    Oracle-specific configuration, or Oracle-specific deployment
    instructions.
-   Use PostgreSQL-compatible SQLAlchemy models, queries, constraints,
    indexes, transactions, and migrations.
-   Use Alembic for schema changes. Do not rely on manual production
    schema edits.
-   Keep database configuration environment-based; never hardcode
    credentials.
-   If an existing file or requirement mentions Oracle, treat that
    mention as a legacy inconsistency and follow this `CLAUDE.md`
    decision.
-   Do not silently introduce another database. If a separate vector
    store or other persistence system is proposed, explain why and ask
    for approval first.

### Other technology rules

-   FastAPI is the backend framework. Do not substitute Django, Flask,
    or another backend framework without approval.
-   React + TypeScript is the frontend stack. Do not silently replace it
    with another framework.
-   Tailwind CSS + shadcn/ui is the styling and component approach. Do
    not add another CSS framework or UI component library (e.g. MUI,
    Bootstrap, Chakra) without approval.
-   SQLAlchemy is the ORM and Alembic is the migration tool.
-   Authentication uses server-side sessions stored in PostgreSQL and
    identified by an opaque session cookie (`HttpOnly`, `Secure` in
    deployed environments, `SameSite`). State-changing requests need
    CSRF protection. Do not use JWT/bearer tokens or store credentials
    in browser storage without approval.
-   Accounts (owner decisions, 2026-12-10): users log in with email +
    password. Sessions last at most 7 days and expire after 24 hours of
    inactivity. Customers self-register, but can log in only after
    opening the emailed confirmation link (owner decision, 2026-12-21;
    login before that is refused with `403 email_not_verified`);
    admins are created only through the CLI; garage staff only through
    the garages module. Registering a used email returns `email_taken`
    (enumeration trade-off accepted). Details: `DESIGN.md` §4 and §11.
-   Password reset and email verification (owner approval, 2026-12-18;
    details in `DESIGN.md` §11): one-time emailed links (reset 1 hour,
    verification 24 hours; only token hashes stored, in
    `account_tokens`). A reset logs the user out everywhere and also
    confirms the email. Confirming is required to log in (2026-12-21,
    above); a new link can be asked for without logging in, and an
    operator can confirm with the CLI (`confirm-email`). Accounts an
    admin creates start verified. Email goes through the `EmailSender`
    interface in `app/core/email.py` (stdlib SMTP, no new dependency);
    Gmail SMTP is for testing only and the production provider is still
    open (D-4). Tests and CI never send real email.
-   Marketplace scope (owner decisions, 2026-12-10; details in
    `DESIGN.md` §1.1):
    -   Offers are itemized (labor, parts and diagnostic lines; the
        server computes the total) and flagged as an estimate or
        confirmed.
    -   Photos now, videos later.
    -   Contact goes through in-app messages. A user's own phone and
        email are never public. Garages' phone, email and website are
        hidden too: only admins and the garage's own staff see them; the
        API never sends them to customers or the public, and the profile
        shows a blurred placeholder with a message button (owner
        decision, 2026-12-21).
    -   A request is a live board (owner decision, 2026-12-21): every
        verified garage that offers the service and serves the location
        sees it while it is open and can send an offer; garages that
        match later see it too. The customer does not pick garages, and
        can cancel only before accepting an offer.
    -   Admins create garages and their owner accounts (CLI); garages
        start `PENDING` and an admin verifies them.
    -   Community posts by customers and garage staff; reports go to an
        admin review queue.
-   Repair workflow (owner decisions, 2026-12-13; details in
    `DESIGN.md` §1.1 and §6):
    -   Phase 3 (requests, quotes, bookings) is built before Phase 2
        (community).
    -   Requests reach every matching garage (2026-12-21, above; this
        replaces "at most 5 garages the customer picks", and with it the
        planned premium limit of 10). Matching garages are notified when
        the request is sent. After booking, only garages that quoted
        keep seeing it.
    -   Accepting a quote confirms the booking at once (D-10).
    -   The garage marks the repair done; the customer then confirms
        it. It completes automatically 3 days after the garage marked
        it done if the customer does nothing (D-12).
    -   A customer who disagrees opens a dispute instead of confirming.
        It goes to an admin queue, and the admin decides: completed, or
        back to repair (partly settles D-2).
    -   The exact address is shown only to the booked garage; other
        garages see the district and an approximate location.
    -   Approved new frontend dependencies: `leaflet`, `react-leaflet`,
        `@types/leaflet`. **Not approved:** Sonner.
-   Photo storage (owner decision, 2026-12-17, D-20): approved
    `Pillow`, `boto3` and an S3-compatible server for local development
    and CI: SeaweedFS, replacing MinIO, whose image left Docker Hub
    (owner decision, 2026-12-18). Uploads go
    to private S3-compatible storage behind a storage interface, as
    designed in `DESIGN.md` §9. Allowed types and size limits stay
    proposed; HEIC stays open (D-14). `python-multipart` approved for
    uploads (2026-12-18). Request photos change only while the request
    is open and no garage has sent an offer (owner decision, 2026-12-18).
    Garage staff add and remove progress photos until the booking is
    completed, and extra-work photos while the proposal is pending; after
    that they are fixed evidence (owner decision, 2026-12-19).
-   Garage photos (owner decision, 2026-12-19; details in `DESIGN.md`
    §1.1 and §9): only the garage's `OWNER` adds and removes them, at
    most 10, and the first is the cover. Everyone sees them without
    logging in while the garage is listed. Admins can remove any, with
    a reason. All are one standard (owner decision, 2026-12-21): the
    server centre-crops each new one to 3:2, at most 1600×1067, and
    every screen shows them at 3:2.
-   Demo hosting (owner decision, 2026-12-20, D-15): a free public demo
    on Render (website and API in one service), Neon (PostgreSQL) and
    Cloudflare R2 (photos). Made-up data only. Account emails go through
    Brevo's SMTP on port 2525 (owner decision, 2026-12-21; Render's free
    plan blocks the usual mail ports); the production email provider is
    still open (D-4). Hosting for
    real customers is still open. Details: `docs/render-demo.md`.
-   Help assistant (owner decisions, 2026-12-19, D-8; details in
    `DESIGN.md` §13): OpenAI `gpt-6-luna` with embeddings over approved
    articles; the `openai` package is approved. No pgvector or vector
    store. A round chat button on every page, open to everyone, also
    without logging in: 10 questions an hour per person, 500 a day for
    the site. Questions are not stored.
    The key stays server-side, in `backend/.env` or the environment
    (`OPENAI_API_KEY`); tests never call the real provider.
    Admins manage the articles; never publish one that contradicts the
    site or states an undecided rule (§9).
-   Frontend linting (owner decision, 2026-12-17): ESLint approved as a
    dev dependency with the standard Vite + React + TypeScript plugins
    (`DESIGN.md` §1.1). Until `typescript-eslint` supports TypeScript 7,
    `typescript` is the `@typescript/typescript6` compatibility package
    and TypeScript 7 is installed as `@typescript/native` (owner
    decision, 2026-12-18).
-   Languages (owner decision, 2026-12-16): the web client is in
    Azerbaijani (default) and English. Approved dependencies: `i18next`
    and `react-i18next`. Every user-facing string goes through `t()` (or
    `N_()` for constants); the English text is the key and
    `frontend/src/i18n/az.json` holds the Azerbaijani. Details:
    `DESIGN.md` §12.
-   Requests, messages, community and notifications (owner decisions,
    2026-12-15; details in `DESIGN.md` §1.1):
    -   A customer can edit a request's title, description and exact
        address only while it is open and no garage has sent an offer.
        The car, service, location and chosen garages never change.
    -   Messages: any logged-in user can message a verified garage, or
        another user they reach from a community post or comment. Garage
        staff reply as the garage. Messages are rate-limited and either
        side can block a conversation. Phones and emails stay hidden.
    -   No contact details in chats (owner decision, 2026-12-19): in
        every chat, a message with a phone number, email, link, messenger
        handle or street address is refused (`422
        contact_info_not_allowed`, the sender sees what was found) and
        the attempt is written to the audit log (kinds only, never the
        details). The check is `app/core/contact_filter.py`, on the
        server. Garage contacts are hidden too (2026-12-21, above).
    -   No contact details anywhere users write for each other (owner
        decisions, 2026-12-21): besides chats, community posts and
        comments, garage questions and answers, reviews, the garage's
        "About" text, repair request titles and descriptions, quotes
        (notes and lines), booking status notes, progress updates,
        extra-work proposals and decisions, and dispute reasons are
        refused the same way (`422 contact_info_not_allowed`, nothing
        saved). Naming a messenger app is refused too ("write me on
        WhatsApp"). The request's exact address is not checked: only the
        booked garage sees it. Every refusal notifies all admins
        (`CONTACT_BLOCKED`: who, where and which kinds, never the text);
        the guard is `notifications/contact_guard.py`. Only chat
        refusals are also written to the audit log.
    -   Community posts have a title, text, a topic (a service category)
        and optionally the car's make, model and year. Text only until
        D-20. Comments, likes and reports; admins hide posts or comments,
        and can delete reports, open or decided (owner decision,
        2026-12-21; the content stays as it is, the audit log keeps a
        record). Logging in opens the home page (2026-12-21).
        Authors delete their own posts and comments: gone for everyone,
        kept for admins' moderation (owner decision, 2026-12-16).
    -   In-app notifications (a bell with an unread count) for the
        repair workflow, new messages and comments on your posts, and
        for admins, refused contact details (2026-12-21). No
        email, SMS or push notifications until D-4 (account emails for
        password reset and verification are the only email).
-   Garage self-management (owner decision, 2026-12-16; details in
    `DESIGN.md` §1.1): only the garage's `OWNER` edits its description,
    public phone, email and website, working hours, services with
    starting prices, service radius, and pauses or resumes new
    requests. `STAFF` members read the profile only. Name, address and
    map location stay admin-only. Staff (membership) management stays
    CLI-only.
-   Suspended garages (owner decision, 2026-12-16, D-22; details in
    `DESIGN.md` §1.1): out of search and new requests; customers
    cannot accept offers they sent earlier; bookings in progress
    continue and their staff keep their logins; existing conversations
    continue, new ones cannot start.
-   Country: Azerbaijan. Maps open on Baku and stay within Azerbaijan;
    locations outside it are refused (`DESIGN.md` §8.1). Times are Baku
    time, phones +994, prices AZN.
-   Demo data: fictional demo garages are always labelled "Demo", are
    never verified, and are hidden unless `SHOW_DEMO_DATA` is on
    (default: on for `local` and `ci` only). Never present demo data as
    real businesses (`DESIGN.md` §14.1).
-   The architecture deck proposes S3-compatible storage and Leaflet +
    OpenStreetMap; preserve these choices unless a documented decision
    changes them.
-   AI/ML capabilities are implemented in Python and integrated through
    clearly defined internal interfaces. Do not couple AI
    provider-specific code throughout the core business domain.

## 3. Product scope and core workflows

Build the product around the following roles and workflows.

### 3.1 Customer

A customer should be able to:

1.  Register, log in, and manage their account.
2.  Create and update vehicle profiles.
3.  Submit a repair request for a vehicle.
4.  Describe symptoms and provide relevant location details.
5.  Optionally upload photos of damage or the vehicle.
6.  Receive relevant garage quotations.
7.  Compare itemized quotations, including labor, parts, diagnostic
    charges, total price, and estimated duration.
8.  Accept one valid quotation.
9.  Confirm and manage the resulting booking.
10. Follow repair status and view progress updates and supporting
    photos.
11. Review proposed additional work and approve or reject it before the
    garage proceeds.
12. Review a completed booking.
13. Use the platform FAQ/RAG assistant.

### 3.2 Garage staff

Garage staff should be able to:

1.  Register or access an authorized garage account.
2.  Manage the garage profile and service specializations, subject to
    platform permissions.
3.  View repair requests for which the garage is eligible.
4.  Submit itemized quotations with proposed prices and estimated
    timing.
5.  Manage accepted bookings.
6.  Update repair progress through defined statuses.
7.  Upload relevant repair-progress evidence.
8.  Propose additional work with itemized charges and wait for customer
    approval.
9.  View relevant customer reviews and garage-related information.

### 3.3 Platform administrators

Authorized administrators should be able to:

1.  Manage customer and garage/platform records within their
    permissions.
2.  Review and manage garage records.
3.  Manage approved FAQ and knowledge-base content.
4.  Support platform operations and dispute handling.
5.  Review relevant operational records and status history.

Do not give ordinary users administrative privileges. Enforce
authorization on the server, not only in the frontend.

### 3.4 Community and messaging (added by the owner, 2026-12-10)

Users can post car questions and advice, comment, like and report posts
(Phase 2), and message garages and other users in the app (Phase 4).
Admins review reported content. Details are planned per phase in
`DESIGN.md`.

## 4. Core marketplace workflow

The intended high-level repair lifecycle is:

1.  **Requested** --- Customer submits a repair request with vehicle,
    issue, location, and optional photos.
2.  **Quoted** --- Eligible garages submit quotations.
3.  **Booked** --- Customer selects and confirms one valid quotation.
4.  **In Repair** --- Garage performs the work and provides progress
    updates.
5.  **Completed** --- Repair is marked complete and the customer can
    leave a review.

Treat this as a product-level lifecycle, not permission to invent every
implementation detail. Define exact allowed transitions, cancellation
behavior, and exceptional states explicitly in the relevant domain
design.

### Quotation requirements

Quotations should support clear itemization. The architecture deck
illustrates these components:

-   Labor cost
-   Spare-parts cost
-   Diagnostic cost
-   Total cost
-   Estimated duration

The backend must calculate or validate totals consistently. Do not trust
client-submitted totals as authoritative.

A customer may accept only one valid offer for a repair request. Prevent
duplicate or competing acceptance through database transactions and
appropriate constraints/locking.

### Additional repair work

Any additional work or associated charges require explicit customer
approval before the garage proceeds. Record the proposal, decision,
relevant amounts, actor, and timestamps so that the approval is
auditable.

### Repair progress evidence

The product emphasizes photo-verified repair tracking. Support
structured status updates and associated photos where appropriate.
Protect uploaded files and ensure only authorized users can access them.

## 5. Backend architecture principles

Use a **modular monolith** for the MVP: one deployable backend
application with clear internal domain boundaries. Do not introduce
microservices merely for organizational neatness.

Keep responsibilities separate:

-   **API layer:** HTTP routing, request/response schemas, dependency
    wiring, and API-level validation.
-   **Application/service layer:** use cases and orchestration of
    business operations.
-   **Domain layer:** business rules, entities/value concepts, and
    lifecycle rules where appropriate.
-   **Persistence layer:** SQLAlchemy models, repositories/data access,
    and database transaction handling.
-   **Infrastructure/integrations:** object storage, maps/geocoding
    adapters, notifications, payment provider adapters, and AI provider
    clients.

Suggested domain modules (adjust only when justified by the actual
implementation):

-   Authentication and users
-   Vehicles
-   Garages and service catalog
-   Repair requests
-   Garage matching
-   Quotations
-   Bookings
-   Repair tracking/status events
-   Additional-work approvals
-   Payments and refunds
-   Reviews
-   Notifications
-   Administration
-   FAQ/knowledge base and RAG assistant

Avoid circular imports and cross-module access to another module's
internal implementation. Expose clear interfaces for cross-module
operations.

Do not create abstractions without a concrete need. Prefer simple,
readable, testable code.

## 6. API and data rules

-   Expose a documented HTTPS JSON REST API for the web clients.
-   Use Pydantic schemas for input validation and response contracts.
-   Keep API schemas separate from SQLAlchemy persistence models.
-   Use consistent naming, status codes, error formats, pagination, and
    filtering conventions.
-   Validate ownership and role permissions for every protected
    operation.
-   Never rely on a frontend-only check for access control.
-   Use database foreign keys, unique constraints, check constraints,
    and indexes where they protect real invariants.
-   Use transactions for multi-step operations that must succeed or fail
    together.
-   Design retry-sensitive operations to be safe against duplicate
    submissions.
-   Avoid leaking internal exception details, secrets, or sensitive
    records in API responses and logs.
-   Keep API documentation aligned with implemented behavior.

Do not assume exact table names, endpoint paths, enum values, or field
types until the data model/API design is established. Once established,
update the project documentation and keep implementation consistent.

## 7. Security, privacy, and reliability

Security is a product requirement, not a later enhancement.

-   Store passwords using a modern password-hashing algorithm such as
    Argon2id or bcrypt; never store plaintext passwords.
-   Enforce role-based authorization and record ownership checks
    server-side.
-   Protect sessions/tokens and configure browser security protections
    appropriate to the chosen authentication approach.
-   Use HTTPS in deployed environments.
-   Validate file type, size, and content as appropriate; do not trust
    filename extensions or client MIME types alone.
-   Store uploaded media in private or access-controlled object storage
    and issue access only to authorized users.
-   Keep secrets in environment variables or a secrets manager; never
    commit `.env` files or credentials.
-   Collect only personal data needed for the product.
-   Avoid logging passwords, tokens, payment secrets, or unnecessary
    personal data.
-   Add operational logging and health checks without exposing sensitive
    information.
-   Plan backups and verify restoration procedures.
-   Preserve booking/payment consistency and make retry behavior safe
    against duplicate bookings or charges.

When implementing authentication, uploads, payments, or access control,
add tests for unauthorized and malformed requests as well as successful
flows.

## 8. AI/ML scope and boundaries

The product documents describe AI/ML as a supporting capability, not a
replacement for professional mechanical diagnosis.

### RAG assistant

The RAG assistant should:

-   Retrieve relevant, approved FAQ/platform knowledge.
-   Ground answers in retrieved content.
-   Indicate when available information is insufficient.
-   Never invent platform policies, prices, guarantees, or contractual
    terms.
-   Keep approved knowledge-base content manageable by authorized
    administrators.
-   Be evaluated against representative questions and expected grounded
    answers.

### Garage recommendations

The initial matching/ranking approach should be explainable and
rule-based, using available information such as:

-   Service category/specialization
-   Geographic proximity
-   Stated availability
-   Historical fit, distance, and response record when reliable data
    exists

The architecture deck describes AI rollout as phased. Do not claim that
a recommendation is AI-powered if it is currently produced by
deterministic rules.

### Computer vision and advanced AI

Photo-based damage estimation, virtual part fitment, and other advanced
computer-vision features are not prerequisites for the first core
marketplace workflow. Treat them as later-phase capabilities unless the
project owner explicitly changes MVP scope.

AI-generated repair suggestions must be presented as assistance, not a
definitive mechanical diagnosis. Include appropriate uncertainty and
escalation language.

### AI integration design

-   Keep provider-specific API calls behind adapters/interfaces.
-   Keep API keys server-side.
-   Set timeouts and handle provider failures gracefully.
-   Do not make core booking or quotation correctness depend on an LLM
    response.
-   Test retrieval quality and answer grounding separately from general
    application tests.
-   Do not send unnecessary personal or vehicle-owner data to external
    AI providers.

## 9. Unresolved product decisions --- do not guess

The source documents contain some unresolved or conflicting business
decisions. Do not silently choose a behavior in code. Flag the issue and
ask the project owner before implementing it.

### Payments and refunds

The architecture deck describes the MVP customer paying the garage
directly upon completion. The SRS also requires
payment-status/transaction-reference support through a selected payment
integration and mentions cancellation/refund handling.

These are not yet reconciled. Until explicitly decided:

-   Do not integrate a specific payment provider.
-   Do not assume the platform collects or holds customer funds.
-   Do not invent refund rules, cancellation fees, payment timing, or
    liability allocation.
-   Keep payment-related implementation limited to approved requirements
    and clearly isolated interfaces.
-   Ask for a decision before building a payment flow.

### Other decisions requiring confirmation

-   Exact cancellation rules and allowed cancellation windows (decided
    so far: a customer cancels a request only before accepting an
    offer).
-   Dispute-resolution workflow and responsibility.
-   Garage verification and onboarding procedure (decided so far: the
    admin creates and verifies garages; required documents are open).
-   The map tile provider for production (`DESIGN.md` D-21).
-   Exact notification channels and provider choices (email, SMS, push).
-   Availability definition and how garages maintain it.
-   Final repair categories for the pilot.
-   Exact service-level targets and production availability target.
-   Legal/privacy terms and garage-partner agreement details.
-   Whether subscriptions are part of the first technical MVP or only a
    later pilot/business phase.

The architecture deck proposes a limited Baku pilot with a small number
of repair categories and partner garages. Treat exact pilot numbers and
commercial prices as planning assumptions until approved for
implementation.

## 10. Development workflow for Claude Code

Before implementing a task:

1.  Read this `CLAUDE.md`.
2.  Inspect the relevant existing code and documentation.
3.  Identify the affected domain modules, API contracts, data models,
    migrations, and tests.
4.  Check whether the request conflicts with an established decision or
    unresolved product rule.
5.  If a significant ambiguity exists, explain it and ask before
    proceeding.
6.  Propose a concise implementation plan for non-trivial work.

While implementing:

-   Make focused, incremental changes.
-   Follow existing patterns unless they are demonstrably incorrect.
-   Do not rewrite unrelated modules.
-   Do not add dependencies without explaining why they are needed.
-   Do not change the selected stack or architecture without explicit
    approval.
-   Add or update tests for changed behavior.
-   Add Alembic migrations for database schema changes.
-   Update relevant documentation when contracts, workflows,
    configuration, or architecture change.
-   Keep code typed, readable, and maintainable.
-   Avoid placeholder implementations presented as finished
    functionality.

After implementing:

1.  Run the relevant formatter, linter, type checks, and tests that are
    available in the repository.
2.  Inspect the final diff for unrelated changes, secrets, debug code,
    and inconsistent naming.
3.  Report what changed, files affected, commands/tests run, and any
    failures.
4.  Clearly list remaining work and assumptions.
5.  Never claim tests passed if they were not run.

Do not run destructive commands, delete user data, reset databases, or
overwrite important files without explicit authorization.

## 11. Testing expectations

Use tests to protect business invariants, not just implementation
details.

Prioritize tests for:

-   Registration, authentication, and role permissions.
-   Customer ownership of vehicles and repair requests.
-   Garage eligibility and request visibility.
-   Quotation itemization and total validation.
-   Only one accepted quotation per repair request.
-   Booking creation and duplicate-submission protection.
-   Valid repair status transitions.
-   Additional-work approval before work proceeds.
-   Access control for repair photos and attachments.
-   Reviews only after eligible completed bookings.
-   RAG grounding and insufficient-context fallback.
-   Payment behavior only after payment requirements are approved.

Use isolated test data and a test database. Never run automated tests
against production data.

## 12. Documentation and source-of-truth policy

Use this priority order when interpreting project information:

1.  Explicit decisions confirmed by the project owner in the current
    project work.
2.  This `CLAUDE.md` for confirmed technical decisions and standing
    project rules.
3.  Approved, up-to-date requirements and architecture documents.
4.  Older drafts, diagrams, comments, and legacy code.

The uploaded SRS contains Oracle references. Those references are
superseded by the confirmed PostgreSQL decision in this file.

The architecture deck is the basis for the proposed MVP product workflow
and modular-monolith architecture, except where a later explicit owner
decision changes it.

When a requirement document conflicts with this file or with another
approved source:

-   Do not silently reconcile it.
-   State the exact conflict and its impact.
-   Follow an already confirmed owner decision where one exists.
-   Otherwise ask the project owner to decide.
-   After a decision is made, update this file and the relevant
    requirements/design documentation so the conflict does not recur.

Do not treat an assumption, suggestion, generated plan, or unapproved
code change as an approved product decision.

## Plugin and skill precedence

This file overrides any installed plugin or skill. In particular, a
"minimal change" style (e.g. ponytail) never removes required tests,
migrations, authorization checks, or documentation updates.
`shortcut:` comments are allowed only for deliberately deferred,
non-critical work and must state when to revisit; they are never
allowed for security, authorization, payments, or data integrity.

## 13. Definition of done

A task is not complete merely because code was generated.

A task is complete when:

-   The requested behavior is implemented within the agreed scope.
-   Relevant validation and authorization are present.
-   Database changes are represented by migrations where needed.
-   Relevant tests are added or updated and run where possible.
-   Documentation is updated when necessary.
-   No unapproved technology or business rule has been introduced.
-   Claude Code reports the changes, verification performed, and known
    limitations honestly.

------------------------------------------------------------------------

**Standing instruction:** Preserve Mufta.az's confirmed architecture and
business rules. Be explicit about uncertainty. Ask rather than invent.
