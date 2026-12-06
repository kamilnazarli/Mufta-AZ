"""FastAPI application factory and router registration."""

from fastapi import FastAPI

from app import health
from app.core.errors import register_error_handlers
from app.core.request_id import RequestIdMiddleware

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Mufta.az API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)

    app.include_router(health.router, prefix=API_PREFIX)
    # Domain module routers (app/modules/<module>/api.py) are registered here.

    return app


app = create_app()
