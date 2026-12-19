"""HTTP routes for in-app messages. Any logged-in user; access is checked per conversation."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.pagination import Page, PageParamsDep
from app.core.rate_limit import RateLimiter
from app.db.session import get_db
from app.modules.accounts.dependencies import CurrentUserDep
from app.modules.accounts.service import CurrentUser
from app.modules.messaging import service
from app.modules.messaging.domain import MESSAGES_PER_10_MINUTES, NEW_CONVERSATIONS_PER_HOUR
from app.modules.messaging.schemas import (
    ConversationDetailResponse,
    ConversationResponse,
    ConversationStart,
    MessageCreate,
    MessagePageResponse,
)

router = APIRouter(prefix="/conversations", tags=["messages"])

DbDep = Annotated[Session, Depends(get_db)]
_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not logged in"},
    403: {"description": "CSRF check failed"},
    404: {"description": "Not your conversation, or no such garage, post or comment"},
    409: {"description": "`conversation_blocked` or `not_blocked_by_you`"},
    422: {
        "description": "Invalid input, `cannot_message_self`, or `contact_info_not_allowed` "
        "(the message holds a phone, email, link, handle or street address; `details` lists "
        "each as `{kind, text}`)"
    },
    429: {"description": "Too many messages (`rate_limited`)"},
}


@dataclass
class MessagingLimiters:
    messages: RateLimiter = field(
        default_factory=lambda: RateLimiter(MESSAGES_PER_10_MINUTES, 10 * 60)
    )
    conversations: RateLimiter = field(
        default_factory=lambda: RateLimiter(NEW_CONVERSATIONS_PER_HOUR, 60 * 60)
    )


def _limit(request: Request, name: str, user: CurrentUser) -> RateLimiter:
    limiter: RateLimiter = getattr(request.app.state.messaging_limiters, name)
    wait = limiter.retry_after(str(user.id))
    if wait is not None:
        raise AppError(
            429,
            "rate_limited",
            "You have sent many messages recently. Please try again later.",
            headers={"Retry-After": str(wait)},
        )
    return limiter


def _now() -> datetime:
    return datetime.now(UTC)


@router.get(
    "",
    response_model=Page[ConversationResponse],
    summary="Your conversations (and your garage's), latest first",
    responses=_ERRORS,
)
def list_conversations(db: DbDep, user: CurrentUserDep, page: PageParamsDep) -> dict[str, Any]:
    items, total = service.list_conversations(
        db, user_id=user.id, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start (or find) a conversation with a verified garage or a community author",
    description="201 when new, 200 when you already have one.",
    responses=_ERRORS,
)
def start_conversation(
    body: ConversationStart, request: Request, response: Response, db: DbDep, user: CurrentUserDep
) -> service.ConversationView:
    limiter = _limit(request, "conversations", user)
    if body.garage_id is not None:
        view, created = service.start_with_garage(db, user_id=user.id, garage_id=body.garage_id)
    else:
        view, created = service.start_with_user(
            db, user_id=user.id, via_post_id=body.via_post_id, via_comment_id=body.via_comment_id
        )
    if created:
        limiter.record(str(user.id))
    else:
        response.status_code = status.HTTP_200_OK
    return view


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Open a conversation (marks it read)",
    responses=_ERRORS,
)
def open_conversation(
    conversation_id: uuid.UUID, db: DbDep, user: CurrentUserDep
) -> service.ConversationView:
    return service.open_conversation(
        db, user_id=user.id, conversation_id=conversation_id, now=_now()
    )


@router.get(
    "/{conversation_id}/messages",
    response_model=MessagePageResponse,
    summary="Older messages, the page just before message `before` (oldest first)",
    responses=_ERRORS,
)
def earlier_messages(
    conversation_id: uuid.UUID, before: uuid.UUID, db: DbDep, user: CurrentUserDep
) -> dict[str, object]:
    messages, has_earlier = service.earlier_messages(
        db, user_id=user.id, conversation_id=conversation_id, before_id=before
    )
    return {"messages": messages, "has_earlier": has_earlier}


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message (the other side is notified)",
    responses=_ERRORS,
)
def send_message(
    conversation_id: uuid.UUID,
    body: MessageCreate,
    request: Request,
    db: DbDep,
    user: CurrentUserDep,
) -> service.ConversationView:
    limiter = _limit(request, "messages", user)
    view = service.send_message(
        db, user_id=user.id, conversation_id=conversation_id, body=body.body, now=_now()
    )
    limiter.record(str(user.id))
    return view


@router.post(
    "/{conversation_id}/block",
    response_model=ConversationResponse,
    summary="Block the conversation: no one can write in it (safe to repeat)",
    responses=_ERRORS,
)
def block(conversation_id: uuid.UUID, db: DbDep, user: CurrentUserDep) -> service.ConversationView:
    return service.set_blocked(
        db, user_id=user.id, conversation_id=conversation_id, blocked=True, now=_now()
    )


@router.post(
    "/{conversation_id}/unblock",
    response_model=ConversationResponse,
    summary="Unblock a conversation you blocked (safe to repeat)",
    responses=_ERRORS,
)
def unblock(
    conversation_id: uuid.UUID, db: DbDep, user: CurrentUserDep
) -> service.ConversationView:
    return service.set_blocked(
        db, user_id=user.id, conversation_id=conversation_id, blocked=False, now=_now()
    )
