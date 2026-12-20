"""Browser security headers (DESIGN.md §11). The content policy applies to the
web client's pages, when this app serves them (see `app.main`)."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings, get_settings

# The API docs load their own scripts from a CDN, so the policy would break them.
_DOCS_PATH = "/api/docs"


def _content_policy(settings: Settings) -> str:
    photos = settings.s3_public_endpoint_url or settings.s3_endpoint_url or ""
    return "; ".join(
        (
            "default-src 'self'",
            # Map tiles and photo links are on other hosts.
            f"img-src 'self' data: blob: https: {photos}".rstrip(),
            "style-src 'self' 'unsafe-inline'",
            "font-src 'self' data:",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        )
    )


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                settings = get_settings()
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                # OpenStreetMap needs the site's address with each tile request.
                headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                if settings.cookies_secure:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
                html = headers.get("content-type", "").startswith("text/html")
                if html and scope["path"] != _DOCS_PATH:
                    headers["Content-Security-Policy"] = _content_policy(settings)
            await send(message)

        await self.app(scope, receive, send_with_headers)
