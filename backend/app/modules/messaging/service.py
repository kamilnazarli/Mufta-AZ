"""Messaging use cases. Every read and write first works out which side of the
conversation the caller is on; someone on neither side gets 404."""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import ColumnElement, func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.accounts import service as accounts
from app.modules.audit import service as audit
from app.modules.audit.domain import AuditAction, AuditEntity
from app.modules.community import service as community
from app.modules.garages import service as garages
from app.modules.garages.domain import VerificationStatus
from app.modules.messaging.contact_filter import find_contacts
from app.modules.messaging.domain import PREVIEW_LENGTH, THREAD_PAGE_SIZE, CounterpartKind, Side
from app.modules.messaging.models import Conversation, Message
from app.modules.notifications import service as notifications
from app.modules.notifications.domain import NotificationKind


@dataclass(frozen=True)
class Counterpart:
    kind: CounterpartKind
    name: str
    garage_slug: str | None


@dataclass(frozen=True)
class MessageView:
    id: uuid.UUID
    body: str
    sent_by_me: bool
    sender_name: str
    created_at: datetime


@dataclass(frozen=True)
class ConversationView:
    id: uuid.UUID
    counterpart: Counterpart
    as_garage: str | None  # the garage name when the caller answers for a garage
    last_message: str | None
    last_message_at: datetime | None
    unread: bool
    blocked: bool
    blocked_by_me: bool
    messages: list[MessageView] | None = None  # only when one conversation is opened
    has_earlier: bool = False  # older messages exist before `messages`


# --- Starting --------------------------------------------------------------------------


def start_with_garage(
    db: Session, *, user_id: uuid.UUID, garage_id: uuid.UUID
) -> tuple[ConversationView, bool]:
    """Find or start the user's conversation with a verified garage. Returns (view, created)."""
    garage = garages.garage_summaries(db, [garage_id]).get(garage_id)
    if garage is None or garage.verification_status is not VerificationStatus.VERIFIED:
        raise AppError(404, "not_found", "Garage not found.")
    if garage_id in garages.member_garage_ids(db, user_id):
        raise AppError(422, "cannot_message_self", "You cannot message your own garage.")
    existing = db.scalar(
        select(Conversation).where(
            Conversation.user_id == user_id, Conversation.garage_id == garage_id
        )
    )
    return _find_or_create(
        db, existing, Conversation(user_id=user_id, garage_id=garage_id), user_id
    )


def start_with_user(
    db: Session,
    *,
    user_id: uuid.UUID,
    via_post_id: uuid.UUID | None,
    via_comment_id: uuid.UUID | None,
) -> tuple[ConversationView, bool]:
    """Message the author of a visible community post or comment (owner decision 2026-12-15).
    The other user's id never leaves the server: the caller names the post or comment."""
    other = community.author_of(db, post_id=via_post_id, comment_id=via_comment_id)
    if other is None:
        raise AppError(404, "not_found", "Post or comment not found.")
    if other == user_id:
        raise AppError(422, "cannot_message_self", "You cannot message yourself.")
    low, high = sorted((user_id, other))
    existing = db.scalar(
        select(Conversation).where(Conversation.user_id == low, Conversation.other_user_id == high)
    )
    return _find_or_create(db, existing, Conversation(user_id=low, other_user_id=high), user_id)


def _find_or_create(
    db: Session, existing: Conversation | None, new: Conversation, viewer_id: uuid.UUID
) -> tuple[ConversationView, bool]:
    if existing is not None:
        return _views(db, [existing], viewer_id)[0], False
    db.add(new)
    try:
        db.commit()
    except IntegrityError:  # the same pair started one at the same moment
        db.rollback()
        pair = (
            Conversation.garage_id == new.garage_id
            if new.garage_id is not None
            else Conversation.other_user_id == new.other_user_id
        )
        found = db.scalar(select(Conversation).where(Conversation.user_id == new.user_id, pair))
        if found is None:
            raise
        return _views(db, [found], viewer_id)[0], False
    return _views(db, [new], viewer_id)[0], True


# --- Reading ------------------------------------------------------------------------------


def list_conversations(
    db: Session, *, user_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[ConversationView], int]:
    condition = _mine(db, user_id)
    total = db.scalar(select(func.count()).select_from(Conversation).where(condition)) or 0
    rows = db.scalars(
        select(Conversation)
        .where(condition)
        .order_by(
            Conversation.last_message_at.desc().nulls_last(),
            Conversation.created_at.desc(),
            Conversation.id,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    return _views(db, list(rows), user_id), total


def open_conversation(
    db: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID, now: datetime
) -> ConversationView:
    """The latest page of messages, oldest first. Opening marks the caller's side read,
    with its new-message notifications, so the bell does not count chats already read."""
    conversation, side = _participant(db, user_id, conversation_id, lock=True)
    if side is Side.USER:
        conversation.user_read_at = now
    else:
        conversation.other_read_at = now
    notifications.mark_messages_read(
        db,
        user_ids=_side_users(db, conversation, side),
        conversation_id=conversation.id,
        now=now,
    )
    db.commit()
    messages, has_earlier = _page(db, conversation, side, before=None)
    view = _views(db, [conversation], user_id)[0]
    return replace(view, messages=messages, has_earlier=has_earlier)


def earlier_messages(
    db: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID, before_id: uuid.UUID
) -> tuple[list[MessageView], bool]:
    """The page of messages just before message `before_id`, oldest first.

    Reading older pages does not change what is marked read.
    """
    conversation, side = _participant(db, user_id, conversation_id, lock=False)
    before = db.get(Message, before_id)
    if before is None or before.conversation_id != conversation.id:
        raise AppError(404, "not_found", "Message not found.")
    return _page(db, conversation, side, before=before)


def _page(
    db: Session, conversation: Conversation, side: Side, *, before: Message | None
) -> tuple[list[MessageView], bool]:
    query = select(Message).where(Message.conversation_id == conversation.id)
    if before is not None:
        query = query.where(
            tuple_(Message.created_at, Message.id) < tuple_(before.created_at, before.id)
        )
    rows = db.scalars(
        query.order_by(Message.created_at.desc(), Message.id.desc()).limit(THREAD_PAGE_SIZE + 1)
    ).all()
    has_earlier = len(rows) > THREAD_PAGE_SIZE
    names = _side_names(db, conversation)
    messages = [
        MessageView(
            id=m.id,
            body=m.body,
            sent_by_me=Side(m.sender_side) is side,
            sender_name=names[Side(m.sender_side)],
            created_at=m.created_at,
        )
        for m in reversed(rows[:THREAD_PAGE_SIZE])
    ]
    return messages, has_earlier


# --- Writing ------------------------------------------------------------------------------


def send_message(
    db: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID, body: str, now: datetime
) -> ConversationView:
    conversation, side = _participant(db, user_id, conversation_id, lock=True)
    if conversation.blocked_by is not None:
        db.rollback()
        raise AppError(409, "conversation_blocked", "This conversation is blocked.")
    _refuse_contact_details(db, user_id=user_id, conversation=conversation, body=body)
    db.add(
        Message(
            conversation_id=conversation.id, sender_id=user_id, sender_side=side.value, body=body
        )
    )
    conversation.last_message_at = now
    if side is Side.USER:
        conversation.user_read_at = now
    else:
        conversation.other_read_at = now
    names = _side_names(db, conversation)
    notifications.notify(
        db,
        _side_users(db, conversation, Side.OTHER if side is Side.USER else Side.USER),
        NotificationKind.MESSAGE_RECEIVED,
        {"conversation_id": str(conversation.id), "sender_name": names[side]},
        skip=user_id,
    )
    db.commit()
    return open_conversation(db, user_id=user_id, conversation_id=conversation.id, now=now)


def _refuse_contact_details(
    db: Session, *, user_id: uuid.UUID, conversation: Conversation, body: str
) -> None:
    """Contact goes through Mufta chats only (owner decision, 2026-12-19): a message with a
    phone, email, link, messenger handle or street address is refused and the attempt is
    audited. The audit keeps only the kinds found, never the details themselves."""
    found = find_contacts(body)
    if not found:
        return
    kinds = sorted({m.kind.value for m in found})
    audit.record(
        db,
        actor_id=user_id,
        action=AuditAction.MESSAGE_CONTACT_BLOCKED,
        entity_type=AuditEntity.CONVERSATION,
        entity_id=conversation.id,
        details={"kinds": kinds},
    )
    db.commit()
    raise AppError(
        422,
        "contact_info_not_allowed",
        "Phone numbers, emails, links, social media handles and addresses "
        "can't be shared in Mufta chats.",
        details=[{"kind": m.kind.value, "text": m.text} for m in found],
    )


def set_blocked(
    db: Session, *, user_id: uuid.UUID, conversation_id: uuid.UUID, blocked: bool, now: datetime
) -> ConversationView:
    """Block (no one can write) or unblock. Only the side that blocked can unblock.
    Repeating either is safe."""
    conversation, side = _participant(db, user_id, conversation_id, lock=True)
    if blocked and conversation.blocked_by is None:
        conversation.blocked_by, conversation.blocked_at = side.value, now
    elif not blocked and conversation.blocked_by is not None:
        if conversation.blocked_by != side.value:
            db.rollback()
            raise AppError(409, "not_blocked_by_you", "Only the side that blocked can unblock it.")
        conversation.blocked_by = conversation.blocked_at = None
    db.commit()
    return _views(db, [conversation], user_id)[0]


# --- Helpers ------------------------------------------------------------------------------


def _mine(db: Session, user_id: uuid.UUID) -> ColumnElement[bool]:
    garage_ids = garages.member_garage_ids(db, user_id)
    conditions = [Conversation.user_id == user_id, Conversation.other_user_id == user_id]
    if garage_ids:
        conditions.append(Conversation.garage_id.in_(garage_ids))
    return or_(*conditions)


def _side_of(db: Session, conversation: Conversation, user_id: uuid.UUID) -> Side | None:
    if conversation.user_id == user_id:
        return Side.USER
    if conversation.other_user_id == user_id:
        return Side.OTHER
    if conversation.garage_id is not None and conversation.garage_id in garages.member_garage_ids(
        db, user_id
    ):
        return Side.OTHER
    return None


def _participant(
    db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID, *, lock: bool = False
) -> tuple[Conversation, Side]:
    statement = select(Conversation).where(Conversation.id == conversation_id)
    if lock:
        statement = statement.with_for_update()
    conversation = db.scalar(statement)
    side = _side_of(db, conversation, user_id) if conversation is not None else None
    if conversation is None or side is None:
        db.rollback()
        raise AppError(404, "not_found", "Conversation not found.")
    return conversation, side


def _side_users(db: Session, conversation: Conversation, side: Side) -> list[uuid.UUID]:
    if side is Side.USER:
        return [conversation.user_id]
    if conversation.other_user_id is not None:
        return [conversation.other_user_id]
    assert conversation.garage_id is not None  # noqa: S101  (CHECK one_counterpart)
    return garages.member_user_ids(db, conversation.garage_id)


def _side_names(db: Session, conversation: Conversation) -> dict[Side, str]:
    """Display names: public user names, or the garage's business name."""
    users = {conversation.user_id}
    if conversation.other_user_id is not None:
        users.add(conversation.other_user_id)
    names = accounts.public_names(db, users)
    if conversation.garage_id is not None:
        garage = garages.garage_summaries(db, [conversation.garage_id]).get(conversation.garage_id)
        other = garage.name if garage is not None else "Garage"
    else:
        assert conversation.other_user_id is not None  # noqa: S101  (CHECK one_counterpart)
        other = names.get(conversation.other_user_id, "Mufta user")
    return {Side.USER: names.get(conversation.user_id, "Mufta user"), Side.OTHER: other}


def _views(
    db: Session, conversations: list[Conversation], viewer_id: uuid.UUID
) -> list[ConversationView]:
    if not conversations:
        return []
    ids = [c.id for c in conversations]
    rows = db.execute(
        select(Message.conversation_id, Message.body)
        .where(Message.conversation_id.in_(ids))
        .ext(distinct_on(Message.conversation_id))
        .order_by(Message.conversation_id, Message.created_at.desc(), Message.id.desc())
    )
    latest = {conversation_id: body for conversation_id, body in rows}
    garage_ids = {c.garage_id for c in conversations if c.garage_id is not None}
    summaries = garages.garage_summaries(db, garage_ids)
    user_ids = {c.user_id for c in conversations} | {
        c.other_user_id for c in conversations if c.other_user_id is not None
    }
    names = accounts.public_names(db, user_ids)
    views = []
    for c in conversations:
        side = _side_of(db, c, viewer_id)
        assert side is not None  # noqa: S101  (callers only pass the viewer's conversations)
        garage = summaries.get(c.garage_id) if c.garage_id is not None else None
        if side is Side.USER and garage is not None:
            counterpart = Counterpart(CounterpartKind.GARAGE, garage.name, garage.slug)
        elif side is Side.USER:
            assert c.other_user_id is not None  # noqa: S101  (CHECK one_counterpart)
            counterpart = Counterpart(
                CounterpartKind.USER, names.get(c.other_user_id, "Mufta user"), None
            )
        else:
            counterpart = Counterpart(
                CounterpartKind.USER, names.get(c.user_id, "Mufta user"), None
            )
        read_at = c.user_read_at if side is Side.USER else c.other_read_at
        body = latest.get(c.id)
        views.append(
            ConversationView(
                id=c.id,
                counterpart=counterpart,
                as_garage=garage.name if side is Side.OTHER and garage is not None else None,
                last_message=_preview(body) if body else None,
                last_message_at=c.last_message_at,
                unread=c.last_message_at is not None
                and (read_at is None or read_at < c.last_message_at),
                blocked=c.blocked_by is not None,
                blocked_by_me=c.blocked_by == side.value,
            )
        )
    return views


def _preview(body: str) -> str:
    text = " ".join(body.split())
    return text if len(text) <= PREVIEW_LENGTH else text[: PREVIEW_LENGTH - 1].rstrip() + "…"
