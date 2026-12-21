# Mufta.az

Automotive repair marketplace for Baku: customers compare itemized garage
quotations, book a garage, and follow repair progress.

- Draft technical design: [`DESIGN.md`](DESIGN.md)
- Free public demo on Render: [`docs/render-demo.md`](docs/render-demo.md)

## Layout

```
backend/    FastAPI + SQLAlchemy + Alembic (Python, managed with uv)
frontend/   React + TypeScript + Vite + Tailwind CSS + shadcn/ui (Radix, Nova preset)
docker/     Local container helpers (Postgres init scripts)
.github/    CI (GitHub Actions)
```

## Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 26 LTS (same as CI)
- Docker Desktop

## Run locally

```sh
cp .env.example .env                    # set local Postgres and photo storage passwords
docker compose up -d db seaweedfs       # PostgreSQL (also creates mufta_test) and photo storage
# Port 5432 already used (e.g. by a locally installed Postgres)? Set
# POSTGRES_PORT=5433 in .env and use port 5433 in backend/.env too.

cd backend
cp .env.example .env                    # same password as above
uv sync
uv run alembic upgrade head
uv run python -m app.modules.media.cli ensure-bucket   # once: the private photo bucket
uv run uvicorn app.main:app --reload    # http://localhost:8000/api/docs
# Create the first admin (prompts for the password twice):
uv run python -m app.modules.accounts.cli create-admin --email admin@example.com --full-name "Admin"
# Forgot a password? Set a new one (prompted twice; logs that account out everywhere):
uv run python -m app.modules.accounts.cli set-password --email garage@example.com
# The help assistant's starter articles (safe to repeat; never overwrites edits):
uv run python -m app.modules.knowledge.cli import-starter
# Optional: add the 10 fictional demo garages (safe to repeat):
uv run python -m app.modules.garages.cli seed-demo

cd ../frontend
npm install
npm run dev                             # http://localhost:5173
```

Or run Postgres, SeaweedFS and the API together: `docker compose up --build`.
SeaweedFS serves the S3 API at http://localhost:8333 (the `S3_*` keys from `.env`).

## Share the dev version (Cloudflare quick tunnel)

Lets teammates try the app from your PC over HTTPS. It is for feedback only,
not production: it uses your dev database, and stops when your PC or the
tunnel stops. Install the tunnel tool once:
`winget install --id Cloudflare.cloudflared`.

Peers get the **production build** (`vite preview`), not the dev server. The
dev server sends about 10 MB of unminified code per page, which took about 50
seconds through the tunnel, and it would also expose the source files.

In PowerShell, using three terminals, in this order:

```powershell
# 1. Frontend: build, then serve the build on port 4173 (rebuild after changes)
cd frontend
npm run build
npm run preview -- --port 4173 --strictPort

# 2. Tunnel: prints a new https://<random>.trycloudflare.com address each time
cloudflared tunnel --no-autoupdate --url http://localhost:4173

# 3. Backend, with that address allowed (paste it in place of <random>)
cd backend
$env:ENVIRONMENT = "staging"        # HTTPS-only cookies
$env:SHOW_DEMO_DATA = "true"        # staging hides demo garages unless this is set
$env:ALLOWED_ORIGINS = '["http://localhost:5173","https://<random>.trycloudflare.com"]'
uv run uvicorn app.main:app --port 8000
```

These settings last only for that terminal; `backend/.env` is unchanged. To go
back to normal local development, close that terminal and start the backend in
a new one. Login cookies are then HTTPS-only (`staging`): to log in on your own
PC at the same time, use Chrome, Edge or Firefox at `http://localhost:4173`.

Photos do not work through the tunnel: their links point at
`localhost:8333`, which only your PC can open.

Stop the tunnel (Ctrl+C) when the review is over. Anyone with the address can
use the site while it runs.

## Checks

Backend (from `backend/`):

```sh
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest            # DB tests run when TEST_DATABASE_URL is set; S3 tests when S3_TEST_ENDPOINT_URL is set
```

Frontend (from `frontend/`):

```sh
npm run typecheck
npm run lint             # ESLint
npm test                 # Vitest
npx playwright install chromium   # first time only
npm run e2e              # Playwright
```

`npm run e2e` runs two kinds of browser tests on their own ports (web 5174, API
8001), so a running dev server is never touched:

- `e2e/*.spec.ts` fake the API inside the browser and need no backend.
- `e2e/journeys/` run the real backend against a dedicated database: register,
  request, offer, accept, repair with extra work, confirm, review; community and
  messages; an admin onboarding a garage from the web. They run only when
  `E2E_DATABASE_URL` is set. Setup migrates that database and creates a verified
  test garage and an admin through the CLIs; names are unique per run, so the
  database needs no cleanup.

```powershell
# Once: create the database (new Docker volumes already have it)
docker compose exec db createdb -U mufta mufta_e2e
# Each run (use your Postgres password, and port 5433 if POSTGRES_PORT is set)
$env:E2E_DATABASE_URL = "postgresql+psycopg://mufta:<password>@localhost:5432/mufta_e2e"
# Optional: the repair journey's photo steps need SeaweedFS (they are skipped without it;
# the journeys use their own bucket, mufta-e2e)
$env:E2E_S3_ENDPOINT_URL = "http://localhost:8333"
$env:E2E_S3_ACCESS_KEY_ID = "<S3_ACCESS_KEY_ID from .env>"
$env:E2E_S3_SECRET_ACCESS_KEY = "<S3_SECRET_ACCESS_KEY from .env>"
npm run e2e
```

Never point `E2E_DATABASE_URL` at the dev or production database.

Add shadcn/ui components with `npx shadcn@latest add <component>`; they are
generated into `frontend/src/components/ui/`.

## Languages

The web client is in Azerbaijani (default) and English, switched with
**AZ | EN** in the header. Wrap every user-facing string in `t("…")`
(`useTranslation()` in components, `i18n.t` elsewhere) or mark constants
with `N_("…")`; the English text is the key. Add the Azerbaijani to
`frontend/src/i18n/az.json` (and English plural forms to `en.json`):
`npm test` fails on a missing translation. See `DESIGN.md` §12.

## API conventions so far

- All endpoints live under `/api/v1`. OpenAPI docs: `/api/docs`.
- Every error uses one envelope:
  `{"error": {"code", "message", "details", "request_id"}}`.
- Every response carries an `X-Request-ID` header.
- Error `code`s are stable `snake_case` strings (e.g. `email_taken`, `csrf_failed`);
  `details` is always a list.
- Health: `GET /api/v1/health` (liveness), `GET /api/v1/health/ready` (database reachable).

## Accounts

Email + password login with server-side sessions (details: `DESIGN.md` §11).

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/auth/register` | Create a customer account and log in |
| `POST /api/v1/auth/login` | Log in |
| `POST /api/v1/auth/logout` | Log out |
| `GET /api/v1/auth/me` | The logged-in user |
| `POST /api/v1/auth/change-password` | Change password; logs out other sessions |
| `POST /api/v1/auth/password-reset/request` | Email a reset link (same answer for unknown emails) |
| `POST /api/v1/auth/password-reset/confirm` | Set a new password with the link's token; logs out every session |
| `POST /api/v1/auth/email-verification/send` | Email a new confirmation link to the logged-in user |
| `POST /api/v1/auth/email-verification/confirm` | Confirm the email with the link's token (no login needed) |
| `PATCH /api/v1/users/me` | Update own name, phone, language |

- Sessions live in the `mufta_session` cookie (`HttpOnly`) and last at most
  7 days, ending after 24 hours without activity.
- Every `POST`/`PUT`/`PATCH`/`DELETE` by a logged-in user must send the
  `X-CSRF-Token` header with the value of the `mufta_csrf` cookie. In the API
  docs, paste it under **Authorize**.
- State-changing requests from other sites are refused by an `Origin` check.
  Allowed frontend origins come from `ALLOWED_ORIGINS` (JSON list; default
  `["http://localhost:5173"]`).
- Admins are created only with the CLI above; garage staff accounts only with
  the garages CLI below or the admin's **New garage** page.
- Frontend pages: `/login`, `/register`, `/account` (redirects to `/login` when
  logged out), `/forgot-password`, `/reset-password` and `/verify-email` (the
  last two are opened from emailed links). The frontend learns who is logged in from `GET /auth/me`; it never
  stores tokens itself.

### Email in local development

Password reset and email confirmation send email through `app/core/email.py`.

- By default (`EMAIL_BACKEND=console`) emails are not sent: the backend prints
  them, link included, to its log. This is allowed only when `ENVIRONMENT` is
  `local` or `ci`. Tests use an in-memory fake and never send email.
- To receive real emails while testing, use the project's Gmail account over
  SMTP (testing only; the production provider is still open, `DESIGN.md` D-4).
  Turn on 2-Step Verification for the Google account, create an app password
  at <https://myaccount.google.com/apppasswords>, and put this in your local
  `backend/.env` (never commit it):

  ```
  EMAIL_BACKEND=smtp
  SMTP_HOST=smtp.gmail.com
  SMTP_PORT=587
  SMTP_USERNAME=muftaaz@gmail.com
  SMTP_PASSWORD=<the 16-character app password>
  EMAIL_FROM=Mufta.az <muftaaz@gmail.com>
  ```

  Gmail allows about 500 emails a day, and mail from a gmail.com address may
  land in spam.
- Links in emails point at `FRONTEND_BASE_URL` (default `http://localhost:5173`).
  Set it to the tunnel address when sharing the dev version.

## Garages

Garage search, profiles, questions and saved garages (details: `DESIGN.md`
§5, §8 and §10).

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/service-categories` | Service categories (English and Azerbaijani names) |
| `GET /api/v1/garages` | List and filter: `q`, `city`, `category`, `min_rating`, `sort=rating\|price\|distance`, `lat`/`lon`, `limit`/`offset` |
| `GET /api/v1/garages/cities` | Cities that have listed garages |
| `GET /api/v1/garages/{slug}` | Garage profile (optional `lat`/`lon` adds the distance) |
| `GET /api/v1/garages/{slug}/reviews` | Reviews, newest first |
| `GET`/`POST /api/v1/garages/{slug}/questions` | Read questions; ask one (logged in, 10 per hour) |
| `POST /api/v1/garages/{slug}/questions/{id}/answer` | Answer (staff of that garage only) |
| `GET /api/v1/users/me/saved-garages` | Own saved garages |
| `PUT`/`DELETE /api/v1/users/me/saved-garages/{garage_id}` | Save or unsave (repeats are harmless) |
| `GET /api/v1/users/me/garages` | Garages the user works for |

Only `VERIFIED` garages are listed, plus demo garages when demo data is shown.
Locations must be in Azerbaijan; others get `location_outside_azerbaijan`.

Frontend pages: `/garages` (search, filters, list or map, "use my location")
and `/garages/{slug}` (profile). Filters live in the URL, so a filtered page
can be shared. The visitor's location is kept in memory only.

### Garage and user administration (web)

Admins manage garages and accounts in the web client: `/admin/garages`
(create a garage with its owner account, verify, suspend, set services),
`/admin/categories` (add, rename, reorder, hide or show service
categories), `/admin/users` (disable or enable customer and garage-staff
accounts) and `/admin/audit-log` (every admin action, and garage owners'
profile changes). The API is under `/api/v1/admin/`
(`DESIGN.md` §10). Admin accounts themselves are still created only with
the CLI.

### Garage profile (web, garage owners)

In the garage workspace, **Garage profile** (`/garage/{id}/profile`) lets
the garage's owner change its description and business contacts (only admins and the garage see them), working
hours, services with starting prices, service radius, and pause or resume
new requests. Other staff members see the page read-only. The garage's
name, address and map location are changed by an admin. Every change is
in the admin audit log.

### Garage administration (CLI, from `backend/`)

```sh
# Create a PENDING garage and its owner account (prompts for the password):
uv run python -m app.modules.garages.cli create-garage --name "Garage name"   --city "Bakı" --address "Street 1" --lat 40.40 --lon 49.86   --phone +994501234567 --owner-email owner@example.com --owner-name "Owner Name"
uv run python -m app.modules.garages.cli verify-garage --slug garage-name    # list it
# Choose its services (category codes) and service radius; needed before it can receive requests:
uv run python -m app.modules.garages.cli set-services --slug garage-name --categories BRAKES ENGINE --radius-km 15
uv run python -m app.modules.garages.cli suspend-garage --slug garage-name   # hide it
uv run python -m app.modules.garages.cli seed-demo     # add or refresh demo garages
uv run python -m app.modules.garages.cli remove-demo   # delete all demo garages
# Local only: community posts and one example repair for this customer and verified garage (needs BRAKES):
uv run python -m app.modules.demo.cli seed --customer-email customer@example.com --garage-slug garage-name
```

Bookings the customer has not confirmed are completed automatically
3 days after the garage marks the repair done (`AUTO_CONFIRM_DAYS`). This
happens whenever bookings are opened; to settle all of them at once, for
example from a daily scheduled job:

```sh
uv run python -m app.modules.bookings.cli complete-overdue
```

### Help assistant

The chat button on every page answers from the published help articles with OpenAI
(`DESIGN.md` §13). Admins write, publish and archive articles at
`/admin/help-articles`. To turn it on, create a key at
<https://platform.openai.com/api-keys>, put it in your local `backend/.env`
(never commit it) and restart the backend. An `OPENAI_API_KEY` environment
variable works too, and wins over the file:

```
OPENAI_API_KEY=<your key>
```

Without a key the chat says the assistant is not available; everything else
works. After changing articles, the model or the prompt, check the answers to
152 sample questions (calls OpenAI; about 2 cents):

```sh
uv run python -m app.modules.knowledge.cli evaluate
```

### Demo data

- Ten fictional garages, each labelled "Demo" and never verified. Phones use the
  unassigned `+994 00` range and emails the reserved `.example` domain.
- `SHOW_DEMO_DATA` decides whether they are listed. Unset: shown when
  `ENVIRONMENT` is `local` or `ci`, hidden everywhere else. Keep them hidden or
  removed in production.
- Their photos are CC0 stock photos from Wikimedia Commons; sources are listed
  in `frontend/public/demo/garages/CREDITS.md`.

### Maps

Maps use Leaflet with OpenStreetMap tiles, stay within Azerbaijan, and always
show the "© OpenStreetMap contributors" credit. The public
`tile.openstreetmap.org` servers are fine for development, but their usage
policy does not allow heavy production traffic. Choose a tile provider before
launch (`DESIGN.md` D-21).
