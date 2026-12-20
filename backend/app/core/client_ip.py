"""The visitor's real address behind a hosting provider's proxy.

Without this every visitor shares the proxy's address, and so shares one set
of per-IP rate limits. Off unless CLIENT_IP_HEADER is set.
"""

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import get_settings


class ClientIpMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (name := get_settings().client_ip_header):
            address = Headers(scope=scope).get(name)
            if address:
                scope["client"] = (address, 0)
        await self.app(scope, receive, send)
