"""Unit tests: garage rules and Azerbaijan geography (no database)."""

from datetime import UTC, datetime, time

import pytest

from app.core.geo import BAKU_LAT, BAKU_LON, haversine_km, in_azerbaijan
from app.modules.garages.domain import OpeningSlot, is_open_at, qepik_from_azn, slugify

# --- Geography --------------------------------------------------------------


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (BAKU_LAT, BAKU_LON),  # Baku
        (40.6828, 46.3606),  # Ganja
        (39.2089, 45.4122),  # Nakhchivan city (exclave)
        (38.7543, 48.8506),  # Lankaran, far south
        (41.5626, 48.5126),  # Quba, north
    ],
)
def test_azerbaijani_cities_are_inside(lat: float, lon: float) -> None:
    assert in_azerbaijan(lat, lon)


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (40.1792, 44.4991),  # Yerevan
        (41.7151, 43.8271),  # west of Tbilisi
        (55.7558, 37.6173),  # Moscow
        (35.6892, 51.3890),  # Tehran
        (59.3293, 18.0686),  # Stockholm
        (0.0, 0.0),
    ],
)
def test_places_outside_azerbaijan_are_refused(lat: float, lon: float) -> None:
    assert not in_azerbaijan(lat, lon)


def test_known_limit_the_box_is_a_rectangle() -> None:
    """The check is a rough rectangle, not the real border (documented limitation).

    Its north-west corner covers part of eastern Georgia, including Tbilisi.
    Replace with a real border polygon if this matters; then flip this test.
    """
    assert in_azerbaijan(41.7151, 44.8271)  # Tbilisi


def test_haversine_baku_to_ganja_is_about_300_km() -> None:
    assert haversine_km(BAKU_LAT, BAKU_LON, 40.6828, 46.3606) == pytest.approx(305, abs=10)


def test_haversine_same_point_is_zero() -> None:
    assert haversine_km(BAKU_LAT, BAKU_LON, BAKU_LAT, BAKU_LON) == 0


# --- Slugs ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Nəsimi Avto Servis", "nesimi-avto-servis"),
        ("İçərişəhər Motors", "iceriseher-motors"),
        ("Şüşə & Güc  Garage №1", "suse-guc-garage-1"),
        ("  --Yasamal--  ", "yasamal"),
    ],
)
def test_slugify_transliterates_azerbaijani(name: str, slug: str) -> None:
    assert slugify(name) == slug


def test_slugify_is_length_limited_without_trailing_dash() -> None:
    slug = slugify("a" * 79 + " b")
    assert len(slug) <= 80
    assert not slug.endswith("-")


# --- Opening hours (Baku time, UTC+4) ----------------------------------------

WEEKDAYS_9_TO_18 = [OpeningSlot(day, time(9), time(18)) for day in range(5)]


def test_no_hours_means_unknown_not_closed() -> None:
    assert is_open_at([], datetime(2026, 12, 7, 10, tzinfo=UTC)) is None


def test_open_is_judged_in_baku_time() -> None:
    # Monday 05:30 UTC = 09:30 in Baku: open, although 05:30 would be closed.
    assert is_open_at(WEEKDAYS_9_TO_18, datetime(2026, 12, 7, 5, 30, tzinfo=UTC)) is True
    # Monday 14:30 UTC = 18:30 in Baku: closed, although 14:30 would be open.
    assert is_open_at(WEEKDAYS_9_TO_18, datetime(2026, 12, 7, 14, 30, tzinfo=UTC)) is False


def test_baku_weekday_can_differ_from_utc_weekday() -> None:
    saturday_only = [OpeningSlot(5, time(0), time(6))]
    # Friday 21:00 UTC is already Saturday 01:00 in Baku.
    assert is_open_at(saturday_only, datetime(2026, 12, 11, 21, tzinfo=UTC)) is True


def test_closing_time_is_exclusive() -> None:
    # Monday 14:00 UTC = 18:00 Baku, the closing minute.
    assert is_open_at(WEEKDAYS_9_TO_18, datetime(2026, 12, 7, 14, tzinfo=UTC)) is False


def test_weekend_closed() -> None:
    # Sunday 08:00 UTC = 12:00 Baku.
    assert is_open_at(WEEKDAYS_9_TO_18, datetime(2026, 12, 13, 8, tzinfo=UTC)) is False


# --- Money ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("azn", "qepik"), [(25, 2500), ("25.5", 2550), ("0.005", 1), ("19.99", 1999)]
)
def test_qepik_from_azn(azn: int | str, qepik: int) -> None:
    assert qepik_from_azn(azn) == qepik
