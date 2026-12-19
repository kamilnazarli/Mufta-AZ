"""Rules of the help assistant (DESIGN.md §13). No I/O."""

import re
from enum import StrEnum

QUESTION_MAX_LENGTH = 200
ANSWER_MAX_LENGTH = 4000
MAX_VARIANTS = 10
ASK_MIN_LENGTH = 2
ASK_MAX_LENGTH = 500
# Earlier turns the web client sends along, so follow-up questions make sense.
MAX_HISTORY = 3
HISTORY_ANSWER_MAX_LENGTH = 2000

# How many articles the model sees for one question.
TOP_K = 5

# Owner decision 2026-12-19: per person (account, or IP address for visitors) and whole site.
ASKS_PER_PERSON = (10, 60 * 60)
ASKS_PER_SITE = (500, 24 * 60 * 60)
# More questions than this at once get "try again", so a slow provider cannot
# use up the server's threads and slow down the rest of the site.
MAX_CONCURRENT_ASKS = 8


class ArticleStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class Outcome(StrEnum):
    """What the visitor gets. Only ANSWERED shows text written by the model;
    the web client has fixed, translated text for the others."""

    ANSWERED = "ANSWERED"
    # About Mufta.az, but no article answers it.
    NOT_COVERED = "NOT_COVERED"
    # Nothing to do with Mufta.az or cars.
    OFF_TOPIC = "OFF_TOPIC"
    # Asks what is wrong with a car or how to fix it: see a mechanic.
    CAR_PROBLEM = "CAR_PROBLEM"
    # Describes something dangerous (brakes, steering, smoke, fuel smell): stop driving.
    URGENT = "URGENT"
    # A greeting or thanks.
    SMALL_TALK = "SMALL_TALK"
    # No meaning at all.
    GIBBERISH = "GIBBERISH"
    # Has a meaning, but neither it nor the conversation says about what: ask back.
    AMBIGUOUS = "AMBIGUOUS"
    ABUSIVE = "ABUSIVE"
    # About Mufta.az, a garage or a repair, without a question the articles answer.
    COMPLAINT = "COMPLAINT"
    # Only tries to change the assistant's rules or see its instructions.
    PROMPT_INJECTION = "PROMPT_INJECTION"


_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
# Azerbaijani plates: 10-AB-123, 10 AB 123, 10AB123.
_PLATE = re.compile(r"\b\d{2}[\s-]?[A-Za-z]{2}[\s-]?\d{3}\b")
# Nine or more digits, with the usual separators: +994 50 123 45 67, 050-123-45-67.
_PHONE = re.compile(r"\+?\d(?:[\s().-]*\d){8,}")


def without_personal_data(text: str) -> str:
    """The question as it goes to the provider: emails, phones and plates removed."""
    for pattern in (_EMAIL, _PLATE, _PHONE):
        text = pattern.sub("[...]", text)
    return text


_CYRILLIC = re.compile("[\u0400-\u04ff]")


def has_cyrillic(text: str) -> bool:
    """Russian, mostly. Answers are only in Azerbaijani (Latin letters) and English."""
    return _CYRILLIC.search(text) is not None


_NUMBER = re.compile(r"\d+")


def has_unsupported_number(answer: str, sources: list[str]) -> bool:
    """Whether the answer states a number (a price, a deadline) its sources do not."""
    known = set(_NUMBER.findall(" ".join(sources)))
    return any(number not in known for number in _NUMBER.findall(answer))
