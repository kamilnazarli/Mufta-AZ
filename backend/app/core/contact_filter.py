"""Find contact details in chats (owner decision, 2026-12-19) and in public texts:
community posts and comments, garage questions and answers, reviews and garage
descriptions, repair requests, quotes and booking notes (owner decisions, 2026-12-21).

Mufta texts must not carry phone numbers, emails, links, messenger handles or
street addresses, or even name a messenger app ("write me on WhatsApp"): contact
goes through the site. A message that contains any
of them is refused, not changed. This is a deterrent for casual sharing, not
an airtight filter: numbers written out as words, for example, still pass.

The checks are tuned so ordinary repair talk passes: prices ("85 AZN",
"1 200 ₼"), car years, mileage ("150 000 km"), times ("9 to 18"), dates and
part numbers.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum


class ContactKind(StrEnum):
    PHONE = "phone"
    EMAIL = "email"
    LINK = "link"
    HANDLE = "handle"
    MESSENGER = "messenger"  # a messenger app named, with no handle (2026-12-21)
    ADDRESS = "address"


@dataclass(frozen=True)
class ContactMatch:
    kind: ContactKind
    text: str  # as written in the message


# Azerbaijani operator and city codes after the leading 0 (or after +994):
# mobile 10, 50, 51, 55, 60, 70, 77, 99; Baku landlines 12; Sumgait 18.
_AZ_CODES = frozenset({"10", "12", "18", "50", "51", "55", "60", "70", "77", "99"})

# A run of digits with single separators between them: "050-123 45 67", "(055) 123.45.67".
_DIGIT_RUN = re.compile(r"\+?\(?\d(?:[ \t.\-/()]{0,2}\d){5,}")
# A local number written 123-45-67 or 123 45 67 (Azerbaijani style), alone.
_LOCAL_GROUPED = re.compile(r"^\d{3}[ .\-]\d{2}[ .\-]\d{2}$")
# Words right after a number that make it an amount, not a phone.
_AMOUNT_AFTER = re.compile(
    r"^\s*(?:azn|manat|man\b|₼|\$|usd|eur|€|rub|km|kilometr|кm|км|руб|ман|qəpik|qepik)",
)

_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_EMAIL_SPELLED = re.compile(
    r"\b[\w.+\-]+\s*(?:\[at\]|\(at\)|\{at\}| at )\s*[\w\-]+"
    r"\s*(?:\[dot\]|\(dot\)|\{dot\}| dot |\.)\s*(?:com|ru|az|net|org|info|ua|tr)\b"
)

_TLDS = "az|com|ru|net|org|info|me|io|biz|tr|ge|ua|co|app|site|online|shop|store|link"
_LINK = re.compile(
    r"(?:https?://|www\.)\S+|\b[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)*\.(?:" + _TLDS + r")\b(?:/\S*)?"
)
# Our own site may be named and linked.
_OWN_SITE = re.compile(r"^(?:https?://)?(?:www\.)?(?:[a-z0-9\-]+\.)*mufta\.az(?:[/?#]\S*)?$")

_HANDLE = re.compile(r"(?<![\w.])@[a-z0-9_.]{3,}")
_MESSENGER_HANDLE = re.compile(
    r"\b(?:whatsapp|whats app|wp|vatsap|vatsapp|watsap|watsapp|telegram|teleqram|tg|"
    r"instagram|insta|ig|viber|imo|signal|facebook|fb|tiktok|skype)"
    r"\s*[:\-–=]\s*[a-z0-9_.]{3,}"
)
# A messenger app named on its own. Long names match with any ending, so Azerbaijani
# suffixes count ("vatsapda", "telegramdan"); short ones only as whole words. Left out:
# "signal" (turn signal), "телега" (a cart) and "tg", "ig", "fb", which are too common.
_MESSENGER_NAME = re.compile(
    r"\b(?:whats ?app|vatsapp?|votsapp?|watsapp?|telegram|teleqram|instagram|instaqram|"
    r"viber|vayber|facebook|tiktok|skype|ватсап|вотсап|вацап|телеграм|инстаграм|вайбер|"
    r"фейсбук|тикток|скайп)\w*|\b(?:wp|imo|insta|инста)\b"
)

# Street words followed by a house number: "Nizami küçəsi 25", "Azadlıq pr. 12".
_STREET_NUMBER = re.compile(
    r"\b(?:küçəsi|küçə|küç\.?|kuc\.?|kucesi|prospekti|prospekt|prosp\.?|pr\.|şossesi|"
    r"döngəsi|dalanı|street|st\.|avenue|ave\.?|улица|ул\.?|проспект|пр-т)"
    r"\s*,?\s*(?:№\s*|no\.?\s*|n\s*)?\d+"
)
# Russian order, street word first: "ул. Низами 25", "проспект Азадлыг, д. 12".
_STREET_NAME_NUMBER = re.compile(
    r"(?<![\w])(?:ул\.?|улица|проспект|пр-т)\s*[\w\-]+\s*,?\s*(?:д\.\s*|дом\s*)?\d+"
)
# A flat, house or block number: "mənzil 12", "ev 5", "kv. 4".
_DWELLING_NUMBER = re.compile(
    r"\b(?:mənzil|menzil|ev|bina|blok|korpus|apt\.?|apartment|flat|kv\.?|кв\.?|дом|д\.)"
    r"\s*(?:№\s*|no\.?\s*)?\d+[a-zа-я]?\b"
)


def _normalize(text: str) -> str:
    # NFKC turns full-width and other look-alike digits into plain ones;
    # lower() of "İ" adds a combining dot, which is dropped.
    return unicodedata.normalize("NFKC", text).lower().replace("\u0307", "")


def _is_phone(run: str, after: str) -> bool:
    digits = re.sub(r"\D", "", run)
    if _AMOUNT_AFTER.match(after):
        return False
    if run.startswith("+") and len(digits) >= 8:
        return True
    for prefix in ("00994", "994"):
        if digits.startswith(prefix) and len(digits) - len(prefix) == 9:
            return True
    if len(digits) == 10 and digits[0] == "0" and digits[1:3] in _AZ_CODES:
        return True
    if len(digits) == 9 and digits[:2] in _AZ_CODES:
        return True
    return len(digits) == 7 and bool(_LOCAL_GROUPED.match(run.strip()))


def find_contacts(text: str) -> list[ContactMatch]:
    """Every contact detail in `text`, in order of appearance. Empty when the text is clean."""
    normalized = _normalize(text)
    found: list[tuple[int, ContactMatch]] = []
    taken: list[tuple[int, int]] = []

    def add(kind: ContactKind, match: re.Match[str]) -> None:
        start, end = match.span()
        if any(start < e and s < end for s, e in taken):
            return
        taken.append((start, end))
        # Normalizing can change lengths only for rare characters; fall back to the normalized text.
        original = text[start:end] if len(text) == len(normalized) else match.group()
        found.append((start, ContactMatch(kind, original.strip())))

    for m in _EMAIL.finditer(normalized):
        add(ContactKind.EMAIL, m)
    for m in _EMAIL_SPELLED.finditer(normalized):
        add(ContactKind.EMAIL, m)
    for m in _LINK.finditer(normalized):
        if not _OWN_SITE.match(m.group().rstrip(".,;:!?)")):
            add(ContactKind.LINK, m)
    for m in _MESSENGER_HANDLE.finditer(normalized):
        add(ContactKind.HANDLE, m)
    for m in _HANDLE.finditer(normalized):
        add(ContactKind.HANDLE, m)
    for m in _MESSENGER_NAME.finditer(normalized):
        add(ContactKind.MESSENGER, m)
    for m in _DIGIT_RUN.finditer(normalized):
        if _is_phone(m.group(), normalized[m.end() :]):
            add(ContactKind.PHONE, m)
    for m in _STREET_NUMBER.finditer(normalized):
        add(ContactKind.ADDRESS, m)
    for m in _STREET_NAME_NUMBER.finditer(normalized):
        add(ContactKind.ADDRESS, m)
    for m in _DWELLING_NUMBER.finditer(normalized):
        add(ContactKind.ADDRESS, m)
    return [match for _, match in sorted(found, key=lambda item: item[0])]
