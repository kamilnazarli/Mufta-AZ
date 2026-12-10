"""Garage rules. Pure Python: no I/O, no framework imports."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, time
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.core.geo import BAKU_TZ


class VerificationStatus(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    SUSPENDED = "SUSPENDED"


class MembershipRole(StrEnum):
    OWNER = "OWNER"
    STAFF = "STAFF"


RATING_MIN = 1
RATING_MAX = 5

NAME_MAX_LENGTH = 120
SLUG_MAX_LENGTH = 80
QUESTION_MAX_LENGTH = 1000
ANSWER_MAX_LENGTH = 2000
REVIEW_COMMENT_MAX_LENGTH = 2000

# --- Slugs ----------------------------------------------------------------

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"

# Azerbaijani letters to ASCII. U+0307 is the combining dot that lowercasing
# the capital I-with-dot (U+0130) leaves behind after the I.
_COMBINING_DOT_ABOVE = chr(0x0307)
_TRANSLITERATE = str.maketrans(
    {
        "ə": "e",
        "ı": "i",
        "ö": "o",
        "ü": "u",
        "ğ": "g",
        "ş": "s",
        "ç": "c",
        _COMBINING_DOT_ABOVE: None,
    }
)


def slugify(name: str) -> str:
    """'Nəsimi Avto Servis №1' -> 'nesimi-avto-servis-1'."""
    text = name.lower().translate(_TRANSLITERATE)
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return slug[:SLUG_MAX_LENGTH].rstrip("-")


# --- Working hours ----------------------------------------------------------


@dataclass(frozen=True)
class OpeningSlot:
    """Open on `weekday` (0 = Monday) from `opens_at` to `closes_at`, Baku time."""

    weekday: int
    opens_at: time
    closes_at: time


def is_open_at(slots: Iterable[OpeningSlot], moment: datetime) -> bool | None:
    """Whether the garage is open at `moment` (timezone-aware).

    None when no working hours are known, so the UI can say "hours not listed"
    instead of guessing "closed".
    """
    slots = list(slots)
    if not slots:
        return None
    local = moment.astimezone(BAKU_TZ)
    now = local.time()
    return any(
        slot.weekday == local.weekday() and slot.opens_at <= now < slot.closes_at for slot in slots
    )


# --- Money ----------------------------------------------------------------

CURRENCY = "AZN"


def qepik_from_azn(azn: int | float | str) -> int:
    """Whole qəpik (1 AZN = 100 qəpik)."""
    return int((Decimal(str(azn)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def azn_amount(qepik: int) -> str:
    """2550 -> "25.50": a decimal string, so clients never parse money as a float."""
    sign = "-" if qepik < 0 else ""
    whole, minor = divmod(abs(qepik), 100)
    return f"{sign}{whole}.{minor:02d}"


# --- Listing ------------------------------------------------------------------


class SortOrder(StrEnum):
    RATING = "rating"
    PRICE = "price"
    DISTANCE = "distance"


QUESTION_MIN_LENGTH = 5
