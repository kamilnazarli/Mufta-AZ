# Hosting image: the API and the built web client in one service (DESIGN.md §14).
# Local development uses docker-compose.yml and backend/Dockerfile instead.

FROM node:26-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    MALLOC_MMAP_THRESHOLD_=131072
# (The last line makes freed photo memory go back to the system: the free plan has 512 MB.)
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend ./
COPY --from=web /web/dist ./web
RUN useradd --system --uid 10001 app
USER app
EXPOSE 8000
# One process only: the rate limits are counted in memory. Migrations run here
# because Render's free plan has no separate deploy step. Render sets PORT and
# RENDER_EXTERNAL_URL (the address used in emailed links).
CMD ["sh", "-c", "export FRONTEND_BASE_URL=${FRONTEND_BASE_URL:-${RENDER_EXTERNAL_URL:-http://localhost:8000}}; alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
