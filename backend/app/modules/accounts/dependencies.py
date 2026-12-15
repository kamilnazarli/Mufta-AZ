"""FastAPI dependencies other modules use to require a logged-in user or role.

Every protected endpoint depends on get_current_user (directly or through
require_role). For state-changing methods this also checks the CSRF token,
so endpoints get CSRF protection without extra code.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Request
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.origin_check import SAFE_METHODS
from app.db.session import get_db
from app.modules.accounts import service
from app.modules.accounts.cookies import CSRF_HEADER, SESSION_COOKIE
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser

# Declared as a security scheme so the API docs offer a field for the token.
csrf_header = APIKeyHeader(
    name=CSRF_HEADER,
    scheme_name="CSRF token",
    description="Value of the mufta_csrf cookie. Required on POST/PUT/PATCH/DELETE.",
    auto_error=False,
)


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    csrf_token: Annotated[str | None, Depends(csrf_header)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> CurrentUser:
    """The logged-in user. 401 when the session is missing, expired, or revoked;
    403 `csrf_failed` when a state-changing request lacks the session's CSRF token."""
    user = service.authenticate(
        db,
        token=session_token,
        now=datetime.now(UTC),
        require_csrf=request.method not in SAFE_METHODS,
        csrf_token=csrf_token,
    )
    if user is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    return user


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def get_optional_user(
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> CurrentUser | None:
    """The logged-in user on a public GET page, or None for visitors. Read-only
    routes only: it never checks CSRF, so it must not guard a state change."""
    if session_token is None:
        return None
    return service.authenticate(
        db, token=session_token, now=datetime.now(UTC), require_csrf=False, csrf_token=None
    )


OptionalUserDep = Annotated[CurrentUser | None, Depends(get_optional_user)]


def require_role(*roles: Role) -> Callable[[CurrentUser], CurrentUser]:
    """Dependency factory: the logged-in user must have one of `roles`.

    Roles are not hierarchical: an admin is only allowed where ADMIN is listed.
    Usage: `user: Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]`.
    Ownership of specific records is still checked in each service.
    """
    allowed = frozenset(roles)

    def dependency(user: CurrentUserDep) -> CurrentUser:
        if user.role not in allowed:
            raise AppError(403, "forbidden", "You do not have access to this action.")
        return user

    return dependency
