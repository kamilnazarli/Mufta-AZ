"""Unit tests for vehicle rules."""

from datetime import date

import pytest

from app.modules.vehicles.domain import (
    normalize_plate,
    normalize_text,
    normalize_vin,
    vin_is_valid,
    year_is_valid,
    year_max,
)

TODAY = date(2026, 12, 10)


def test_year_range_is_1950_to_next_year() -> None:
    assert year_max(TODAY) == 2027
    assert year_is_valid(1950, TODAY)
    assert year_is_valid(2027, TODAY)
    assert not year_is_valid(1949, TODAY)
    assert not year_is_valid(2028, TODAY)


def test_text_is_trimmed_but_keeps_capitalization() -> None:
    assert normalize_text("  Land   Cruiser ") == "Land Cruiser"
    assert normalize_text("toyota") == "toyota"


def test_plate_is_uppercased_with_single_spaces() -> None:
    assert normalize_plate(" 10-ab  123 ") == "10-AB 123"


def test_vin_is_uppercased_without_spaces() -> None:
    assert normalize_vin(" 1hgcm82633a 004352 ") == "1HGCM82633A004352"


@pytest.mark.parametrize(
    ("vin", "valid"),
    [
        ("1HGCM82633A004352", True),
        ("WVWZZZ1JZXW000001", True),
        ("1HGCM82633A00435", False),  # 16 characters
        ("1HGCM82633A0043520", False),  # 18 characters
        ("1HGCM82633AO04352", False),  # contains O
        ("IHGCM82633A004352", False),  # contains I
        ("1HGCM82633Q004352", False),  # contains Q
        ("1HGCM82633A00435-", False),
    ],
)
def test_vin_format(vin: str, valid: bool) -> None:
    assert vin_is_valid(vin) is valid
