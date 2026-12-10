"""Reject state-changing requests sent by browsers from other sites (CSRF).

Browsers always send an Origin header on cross-site POST/PUT/PATCH/DELETE
requests, so a request whose Origin is neither this site nor an allowed
frontend origin is refused with 403 `csrf_failed`. Requests without Origin
(non-browser clients) pass; for logged-in requests the per-session CSRF token
check in the accounts module still applies.
"""

from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import get_settings
from app.core.errors import error_response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def origin_allowed(origin: str, host: str | None, allowed: list[str]) -> bool:
    if origin in allowed:
        return True
    # Same-origin: the Origin's host:port is the host the request was sent to.
    netloc = urlsplit(origin).netloc
    return bool(netloc) and netloc == host


class OriginCheckMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        origin = request.headers.get("origin")
        if (
            request.method not in SAFE_METHODS
            and origin is not None
            and not origin_allowed(
                origin, request.headers.get("host"), get_settings().allowed_origins
            )
        ):
            return error_response(
                request, 403, "csrf_failed", "This request came from a site that is not allowed."
            )
        return await call_next(request)
