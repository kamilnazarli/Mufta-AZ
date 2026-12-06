# Mufta.az

Automotive repair marketplace for Baku: customers compare itemized garage
quotations, book a garage, and follow repair progress.

- Project rules and confirmed decisions: [`CLAUDE.md`](CLAUDE.md)
- Draft technical design: [`DESIGN.md`](DESIGN.md)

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
cp .env.example .env                    # set a local Postgres password
docker compose up -d db                 # PostgreSQL (also creates mufta_test)

cd backend
cp .env.example .env                    # same password as above
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload    # http://localhost:8000/api/docs

cd ../frontend
npm install
npm run dev                             # http://localhost:5173
```

Or run Postgres and the API together: `docker compose up --build`.

## Checks

Backend (from `backend/`):

```sh
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest            # DB tests run when TEST_DATABASE_URL is set
```

Frontend (from `frontend/`):

```sh
npm run typecheck
npm test                 # Vitest
npx playwright install chromium   # first time only
npm run e2e              # Playwright
```

Add shadcn/ui components with `npx shadcn@latest add <component>`; they are
generated into `frontend/src/components/ui/`.

## API conventions so far

- All endpoints live under `/api/v1`. OpenAPI docs: `/api/docs`.
- Every error uses one envelope:
  `{"error": {"code", "message", "details", "request_id"}}`.
- Every response carries an `X-Request-ID` header.
- Health: `GET /api/v1/health` (liveness), `GET /api/v1/health/ready` (database reachable).
