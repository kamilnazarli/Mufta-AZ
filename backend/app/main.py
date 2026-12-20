"""FastAPI application factory and router registration."""

from pathlib import Path

from fastapi import FastAPI

from app import health
from app.core.client_ip import ClientIpMiddleware
from app.core.errors import register_error_handlers
from app.core.origin_check import OriginCheckMiddleware
from app.core.request_id import RequestIdMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.modules.accounts import api as accounts_api
from app.modules.accounts.rate_limits import AccountLimiters
from app.modules.audit import api as audit_api
from app.modules.bookings import api as bookings_api
from app.modules.community import api as community_api
from app.modules.garages import api as garages_api
from app.modules.knowledge import api as knowledge_api
from app.modules.media import api as media_api
from app.modules.messaging import api as messaging_api
from app.modules.notifications import api as notifications_api
from app.modules.repair_requests import api as repair_requests_api
from app.modules.vehicles import api as vehicles_api

API_PREFIX = "/api/v1"
# The built web client. Only the hosting image (top-level Dockerfile) has it.
WEB_CLIENT_DIR = Path(__file__).resolve().parents[1] / "web"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Mufta.az API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    # Middleware added last runs first: the request ID is set before the
    # origin check, so its error responses carry one too.
    app.add_middleware(OriginCheckMiddleware)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(ClientIpMiddleware)
    # In-process rate limit counters, one set per app instance.
    app.state.account_limiters = AccountLimiters()
    app.state.booking_limiters = bookings_api.BookingLimiters()
    app.state.garage_limiters = garages_api.GarageLimiters()
    app.state.repair_request_limiters = repair_requests_api.RepairRequestLimiters()
    app.state.community_limiters = community_api.CommunityLimiters()
    app.state.messaging_limiters = messaging_api.MessagingLimiters()
    app.state.assistant = knowledge_api.AssistantState()
    register_error_handlers(app)

    app.include_router(health.router, prefix=API_PREFIX)
    # Domain module routers (app/modules/<module>/api.py) are registered here.
    app.include_router(accounts_api.router, prefix=API_PREFIX)
    app.include_router(accounts_api.users_router, prefix=API_PREFIX)
    app.include_router(accounts_api.admin_router, prefix=API_PREFIX)
    app.include_router(audit_api.router, prefix=API_PREFIX)
    app.include_router(vehicles_api.router, prefix=API_PREFIX)
    app.include_router(garages_api.categories_router, prefix=API_PREFIX)
    app.include_router(garages_api.router, prefix=API_PREFIX)
    app.include_router(garages_api.me_router, prefix=API_PREFIX)
    app.include_router(garages_api.admin_router, prefix=API_PREFIX)
    app.include_router(garages_api.admin_garages_router, prefix=API_PREFIX)
    app.include_router(garages_api.admin_categories_router, prefix=API_PREFIX)
    app.include_router(garages_api.workspace_router, prefix=API_PREFIX)
    app.include_router(repair_requests_api.router, prefix=API_PREFIX)
    app.include_router(repair_requests_api.garage_router, prefix=API_PREFIX)
    app.include_router(bookings_api.accept_router, prefix=API_PREFIX)
    app.include_router(bookings_api.router, prefix=API_PREFIX)
    app.include_router(bookings_api.garage_router, prefix=API_PREFIX)
    app.include_router(bookings_api.admin_router, prefix=API_PREFIX)
    app.include_router(media_api.router, prefix=API_PREFIX)
    app.include_router(notifications_api.router, prefix=API_PREFIX)
    app.include_router(community_api.router, prefix=API_PREFIX)
    app.include_router(community_api.admin_router, prefix=API_PREFIX)
    app.include_router(messaging_api.router, prefix=API_PREFIX)
    app.include_router(knowledge_api.router, prefix=API_PREFIX)
    app.include_router(knowledge_api.admin_router, prefix=API_PREFIX)

    if WEB_CLIENT_DIR.is_dir():
        # API routes win; any other address opens the web client, which does its own routing.
        app.frontend("/", directory=WEB_CLIENT_DIR, fallback="index.html")

    return app


app = create_app()
