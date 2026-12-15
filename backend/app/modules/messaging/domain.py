"""Messaging rules and limits."""

from enum import StrEnum

BODY_MAX_LENGTH = 2000
THREAD_PAGE_SIZE = 50  # messages per page of a thread; older pages via `before`
PREVIEW_LENGTH = 120

# Per user (in-process limiter, DESIGN.md §11).
MESSAGES_PER_10_MINUTES = 30
NEW_CONVERSATIONS_PER_HOUR = 10


class Side(StrEnum):
    """`USER` is the conversation's first user (who wrote to a garage, or the lower
    id of two users); `OTHER` is the garage or the second user."""

    USER = "USER"
    OTHER = "OTHER"


class CounterpartKind(StrEnum):
    GARAGE = "GARAGE"
    USER = "USER"
