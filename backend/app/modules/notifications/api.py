"""HTTP routes for the logged-in user's notifications."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParamsDep
from app.db.session import get_db
from app.modules.accounts.dependencies import CurrentUserDep
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationResponse, UnreadCountResponse

router = APIRouter(prefix="/notifications", tags=["notifications"])

DbDep = Annotated[Session, Depends(get_db)]
_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "CSRF check failed"},
}


@router.get(
    "",
    response_model=Page[NotificationResponse],
    summary="Your notifications, newest first",
    responses=_ERRORS,
)
def list_notifications(
    db: DbDep, user: CurrentUserDep, page: PageParamsDep, unread: bool = False
) -> dict[str, Any]:
    items, total = service.list_notifications(
        db, user_id=user.id, unread_only=unread, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.get(
    "/unread-count",
    response_model=UnreadCountResponse,
    summary="How many notifications you have not read (for the bell)",
    responses=_ERRORS,
)
def unread_count(db: DbDep, user: CurrentUserDep) -> dict[str, int]:
    return {"unread": service.unread_count(db, user_id=user.id)}


@router.post(
    "/{notification_id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Mark one notification read (safe to repeat)",
    responses=_ERRORS,
)
def mark_read(notification_id: uuid.UUID, db: DbDep, user: CurrentUserDep) -> None:
    service.mark_read(db, user_id=user.id, notification_id=notification_id, now=datetime.now(UTC))


@router.post(
    "/read-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Mark all your notifications read",
    responses=_ERRORS,
)
def mark_all_read(db: DbDep, user: CurrentUserDep) -> None:
    service.mark_read(db, user_id=user.id, notification_id=None, now=datetime.now(UTC))
