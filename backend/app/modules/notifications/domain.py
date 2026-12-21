"""Notification kinds. The text is written by the client from the kind and payload,
so the server stays language-neutral (DESIGN.md §12)."""

from enum import StrEnum


class NotificationKind(StrEnum):
    REQUEST_RECEIVED = "REQUEST_RECEIVED"  # garage: a customer sent you a request
    OFFER_RECEIVED = "OFFER_RECEIVED"  # customer: a garage sent an offer
    BOOKING_STATUS = "BOOKING_STATUS"  # either side: the booking changed status
    PROGRESS_POSTED = "PROGRESS_POSTED"  # customer: the garage posted an update
    EXTRA_WORK_PROPOSED = "EXTRA_WORK_PROPOSED"  # customer: approve or reject extra work
    EXTRA_WORK_DECIDED = "EXTRA_WORK_DECIDED"  # garage: the customer answered
    REVIEW_RECEIVED = "REVIEW_RECEIVED"  # garage: a customer reviewed a repair
    MESSAGE_RECEIVED = "MESSAGE_RECEIVED"  # anyone: a new in-app message
    POST_COMMENTED = "POST_COMMENTED"  # anyone: someone commented on your post
    CONTACT_BLOCKED = "CONTACT_BLOCKED"  # admins: someone tried to share contact details
