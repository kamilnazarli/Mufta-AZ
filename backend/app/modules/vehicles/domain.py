"""Vehicle rules. Pure Python: no I/O, no framework imports.

Decisions confirmed by the project owner on 2026-12-10:
- Removing a car archives it (kept for repair history, hidden from the list).
- Make and model are free text.
- Optional fields: fuel type, transmission, plate number, VIN.
"""

import re
from datetime import date
from enum import StrEnum


class FuelType(StrEnum):
    PETROL = "PETROL"
    DIESEL = "DIESEL"
    HYBRID = "HYBRID"
    ELECTRIC = "ELECTRIC"
    LPG = "LPG"
    OTHER = "OTHER"


class Transmission(StrEnum):
    MANUAL = "MANUAL"
    AUTOMATIC = "AUTOMATIC"
    OTHER = "OTHER"


MAKE_MAX_LENGTH = 60
MODEL_MAX_LENGTH = 60
PLATE_MAX_LENGTH = 15

YEAR_MIN = 1950


def year_max(today: date) -> int:
    """Next year's models are often sold before the year starts."""
    return today.year + 1


def year_is_valid(year: int, today: date) -> bool:
    return YEAR_MIN <= year <= year_max(today)


def normalize_text(value: str) -> str:
    """Trim and collapse inner whitespace; keeps the customer's capitalization."""
    return " ".join(value.split())


def normalize_plate(plate: str) -> str:
    """Uppercase with single spaces, e.g. ' 10-ab  123 ' -> '10-AB 123'.

    No format check: Azerbaijani and foreign plates differ.
    """
    return normalize_text(plate).upper()


# 17 characters; I, O and Q are never used in VINs (ISO 3779).
VIN_PATTERN = r"^[A-HJ-NPR-Z0-9]{17}$"
_VIN = re.compile(VIN_PATTERN)


def normalize_vin(vin: str) -> str:
    return "".join(vin.split()).upper()


def vin_is_valid(vin: str) -> bool:
    """Checks an already normalized VIN."""
    return bool(_VIN.fullmatch(vin))
