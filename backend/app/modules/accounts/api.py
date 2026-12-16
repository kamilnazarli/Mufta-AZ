"""HTTP routes for accounts. Each route calls one service function."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts import admin, service
from app.modules.accounts.cookies import (
    SESSION_COOKIE,
    clear_session_cookies,
    set_session_cookies,
)
from app.modules.accounts.dependencies import CurrentUserDep, csrf_header, require_role
from app.modules.accounts.domain import Role, normalize_email
from app.modules.accounts.rate_limits import AccountLimiters
from app.modules.accounts.schemas import (
    AdminUserResponse,
    ChangePasswordRequest,
    DisableUserRequest,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.modules.accounts.service import CurrentUser, ProfileChanges

router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(prefix="/users", tags=["users"])
admin_router = APIRouter(prefix="/admin/users", tags=["admin"])

DbDep = Annotated[Session, Depends(get_db)]
SessionCookie = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]
CsrfHeader = Annotated[str | None, Depends(csrf_header)]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]


def get_limiters(request: Request) -> AccountLimiters:
    limiters: AccountLimiters = request.app.state.account_limiters
    return limiters


LimitersDep = Annotated[AccountLimiters, Depends(get_limiters)]


def _client_ip(request: Request) -> str:
    # Behind a reverse proxy, uvicorn must be started with --proxy-headers
    # (and trusted --forwarded-allow-ips) so this is the real client address.
    return request.client.host if request.client else "unknown"


def _enforce(*checks: tuple[RateLimiter, str]) -> None:
    waits = [w for limiter, key in checks if (w := limiter.retry_after(key)) is not None]
    if waits:
        wait = max(waits)
        raise AppError(
            429,
            "rate_limited",
            "Too many attempts. Please try again later.",
            headers={"Retry-After": str(wait)},
        )


_ERRORS = {
    401: {"description": "Not logged in, or the session has expired"},
    403: {"description": "Account disabled, or CSRF check failed (`csrf_failed`)"},
    409: {"description": "Email already registered (`email_taken`)"},
    422: {"description": "Invalid input or password rules not met"},
    429: {"description": "Too many attempts (`rate_limited`, see Retry-After)"},
}


def _to_response(user: CurrentUser) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=user.role,
        preferred_language=user.preferred_language,
        created_at=user.created_at,
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    summary="Register a customer account and log in",
    responses={k: _ERRORS[k] for k in (403, 409, 422, 429)},
)
def register(
    body: RegisterRequest,
    db: DbDep,
    request: Request,
    response: Response,
    limiters: LimitersDep,
) -> UserResponse:
    ip = _client_ip(request)
    _enforce((limiters.register_ip, ip))
    limiters.register_ip.record(ip)
    now = datetime.now(UTC)
    result = service.register_customer(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        phone=body.phone,
        preferred_language=body.preferred_language,
        now=now,
    )
    set_session_cookies(response, result.session, now)
    return _to_response(result.user)


@router.post(
    "/login",
    response_model=UserResponse,
    summary="Log in with email and password",
    responses={k: _ERRORS[k] for k in (401, 403, 422, 429)},
)
def login(
    body: LoginRequest,
    db: DbDep,
    request: Request,
    response: Response,
    limiters: LimitersDep,
    session_token: SessionCookie = None,
) -> UserResponse:
    ip, account = _client_ip(request), normalize_email(body.email)
    _enforce((limiters.login_ip, ip), (limiters.login_account, account))
    limiters.login_ip.record(ip)
    now = datetime.now(UTC)
    try:
        result = service.login(
            db, email=body.email, password=body.password, previous_token=session_token, now=now
        )
    except AppError as exc:
        if exc.code == "invalid_credentials":
            limiters.login_account.record(account)
        raise
    limiters.login_account.reset(account)
    set_session_cookies(response, result.session, now)
    return _to_response(result.user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out (safe to repeat; needs the CSRF token while the session is live)",
    responses={403: _ERRORS[403]},
)
def logout(
    db: DbDep,
    response: Response,
    csrf_token: CsrfHeader,
    session_token: SessionCookie = None,
) -> None:
    service.logout(db, token=session_token, csrf_token=csrf_token, now=datetime.now(UTC))
    clear_session_cookies(response)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="The logged-in user",
    responses={401: _ERRORS[401]},
)
def me(user: CurrentUserDep) -> UserResponse:
    return _to_response(user)


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change your password; logs out your other sessions",
    responses={k: _ERRORS[k] for k in (401, 403, 422, 429)},
)
def change_password(
    body: ChangePasswordRequest, db: DbDep, user: CurrentUserDep, limiters: LimitersDep
) -> None:
    # Wrong current passwords count as failed logins, so a stolen session
    # cannot be used to guess the password.
    _enforce((limiters.login_account, user.email))
    try:
        service.change_password(
            db,
            user=user,
            current_password=body.current_password,
            new_password=body.new_password,
        )
    except AppError as exc:
        if exc.code == "current_password_incorrect":
            limiters.login_account.record(user.email)
        raise


@users_router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update your own profile (name, phone, language)",
    responses={k: _ERRORS[k] for k in (401, 403, 422)},
)
def update_me(body: UpdateProfileRequest, db: DbDep, user: CurrentUserDep) -> UserResponse:
    changes = ProfileChanges(
        full_name=body.full_name,
        phone=body.phone,
        preferred_language=body.preferred_language,
        fields=frozenset(body.model_fields_set),
    )
    return _to_response(service.update_profile(db, user=user, changes=changes))


# --- Admin: users -------------------------------------------------------------------

_ADMIN_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "Not an admin, or CSRF check failed"},
}


@admin_router.get(
    "",
    response_model=Page[AdminUserResponse],
    summary="Users, newest first (search by email or name)",
    responses=_ADMIN_ERRORS,
)
def admin_list_users(
    db: DbDep,
    user: AdminDep,
    page: PageParamsDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: Role | None = None,
    active: bool | None = None,
) -> dict[str, Any]:
    items, total = admin.list_users(
        db, q=q, role=role, active=active, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.get(
    "/{user_id}",
    response_model=AdminUserResponse,
    summary="One user",
    responses={**_ADMIN_ERRORS, 404: {"description": "No such user"}},
)
def admin_get_user(user_id: uuid.UUID, db: DbDep, user: AdminDep) -> admin.AdminUserView:
    return admin.get_user(db, user_id=user_id)


@admin_router.post(
    "/{user_id}/disable",
    response_model=AdminUserResponse,
    summary="Disable an account and end its sessions (safe to repeat)",
    responses={
        **_ADMIN_ERRORS,
        404: {"description": "No such user"},
        409: {"description": "Admin accounts cannot be disabled here (`cannot_change_admin`)"},
    },
)
def admin_disable_user(
    user_id: uuid.UUID, body: DisableUserRequest, db: DbDep, user: AdminDep
) -> admin.AdminUserView:
    return admin.set_active(db, admin_id=user.id, user_id=user_id, active=False, reason=body.reason)


@admin_router.post(
    "/{user_id}/enable",
    response_model=AdminUserResponse,
    summary="Enable a disabled account (safe to repeat)",
    responses={
        **_ADMIN_ERRORS,
        404: {"description": "No such user"},
        409: {"description": "Admin accounts cannot be changed here (`cannot_change_admin`)"},
    },
)
def admin_enable_user(user_id: uuid.UUID, db: DbDep, user: AdminDep) -> admin.AdminUserView:
    return admin.set_active(db, admin_id=user.id, user_id=user_id, active=True, reason=None)
