"""Session and CSRF cookies.

- mufta_session: the opaque session token. HttpOnly, so scripts cannot read it.
- mufta_csrf: the CSRF token. Readable by the frontend, which sends it back in
  the X-CSRF-Token header on state-changing requests.
"""

from datetime import datetime

from fastapi import Response

from app.core.config import get_settings
from app.modules.accounts.service import IssuedSession

SESSION_COOKIE = "mufta_session"
CSRF_COOKIE = "mufta_csrf"
CSRF_HEADER = "X-CSRF-Token"


def set_session_cookies(response: Response, issued: IssuedSession, now: datetime) -> None:
    secure = get_settings().cookies_secure
    max_age = int((issued.expires_at - now).total_seconds())
    for name, value, httponly in (
        (SESSION_COOKIE, issued.token, True),
        (CSRF_COOKIE, issued.csrf_token, False),
    ):
        response.set_cookie(
            name,
            value,
            max_age=max_age,
            path="/",
            secure=secure,
            httponly=httponly,
            samesite="lax",
        )


def clear_session_cookies(response: Response) -> None:
    secure = get_settings().cookies_secure
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/", secure=secure, samesite="lax")
