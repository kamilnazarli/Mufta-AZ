"""Money helpers shared by every module (DESIGN.md §5, §10).

Amounts are stored as whole qəpik (1 AZN = 100 qəpik) in BIGINT columns and
shown in the API as {"amount": "25.50", "currency": "AZN"}. No floats.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CURRENCY = "AZN"


def qepik_from_azn(azn: int | float | str | Decimal) -> int:
    """Whole qəpik, rounded half up."""
    return int((Decimal(str(azn)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def azn_amount(qepik: int) -> str:
    """2550 -> "25.50": a decimal string, so clients never parse money as a float."""
    sign = "-" if qepik < 0 else ""
    whole, minor = divmod(abs(qepik), 100)
    return f"{sign}{whole}.{minor:02d}"


def parse_azn(text: str) -> int:
    """A client amount such as "25.5" -> 2550 qəpik.

    Raises ValueError for anything that is not a plain non-negative number
    with at most two decimal places (no exponents, no rounding of input).
    """
    cleaned = text.strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError("amount must be a number such as 25.50") from None
    if not value.is_finite() or "e" in cleaned.lower():
        raise ValueError("amount must be a number such as 25.50")
    if value < 0:
        raise ValueError("amount cannot be negative")
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("amount can have at most 2 decimal places")
    return int(value * 100)


def line_total(quantity: Decimal, unit_price: int) -> int:
    """quantity × unit price in qəpik, rounded half up to whole qəpik."""
    return int((quantity * unit_price).quantize(Decimal(1), rounding=ROUND_HALF_UP))
