"""Refuse texts that carry contact details and tell the admins (owner decisions,
2026-12-19 and 2026-12-21).

Every text one user writes for others goes through `refuse_contacts`: chats,
community posts and comments, garage questions and answers, reviews, the garage
description, repair requests, quotes and booking notes. A text with a phone,
email, link, messenger handle or name, or street address is not saved; the
writer sees what was found, and every active admin gets a notification naming
who tried, where and which kinds. The text itself is never stored or sent.
"""

import uuid
from collections.abc import Sequence
from enum import StrEnum

from sqlalchemy.orm import Session

from app.core.contact_filter import find_contacts
from app.core.errors import AppError
from app.modules.accounts import service as accounts
from app.modules.notifications.domain import NotificationKind
from app.modules.notifications.service import notify


class ContactPlace(StrEnum):
    """Where the text was written; the admin's notification names it."""

    CHAT = "chat"
    POST = "post"
    COMMENT = "comment"
    QUESTION = "question"
    ANSWER = "answer"
    REVIEW = "review"
    GARAGE_DESCRIPTION = "garage_description"
    REQUEST = "request"
    QUOTE = "quote"
    BOOKING_NOTE = "booking_note"
    PROGRESS = "progress"
    EXTRA_WORK = "extra_work"
    DISPUTE = "dispute"


def refuse_contacts(
    db: Session, *, actor_id: uuid.UUID, place: ContactPlace, texts: Sequence[str | None]
) -> None:
    """Raise `422 contact_info_not_allowed` if any text holds contact details.

    Call it before the operation writes anything: on a refusal it commits the
    admins' notifications (and whatever the caller already added, such as an
    audit entry) and then raises.
    """
    found = [m for text in texts if text for m in find_contacts(text)]
    if not found:
        return
    notify(
        db,
        accounts.active_admin_ids(db),
        NotificationKind.CONTACT_BLOCKED,
        {
            "place": place.value,
            "kinds": sorted({m.kind.value for m in found}),
            "sender_name": accounts.public_names(db, [actor_id]).get(actor_id, "Someone"),
            "user_id": str(actor_id),
        },
        skip=actor_id,
    )
    db.commit()
    raise AppError(
        422,
        "contact_info_not_allowed",
        "Phone numbers, emails, links, messenger apps and addresses can't be shared on Mufta.az.",
        details=[{"kind": m.kind.value, "text": m.text} for m in found],
    )
