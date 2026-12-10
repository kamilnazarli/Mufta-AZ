"""Integration tests: database constraints on garages (PostgreSQL)."""

import uuid
from datetime import UTC, datetime, time
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.accounts.domain import Role
from app.modules.accounts.models import User
from app.modules.accounts.security import hash_password
from app.modules.garages.models import (
    Garage,
    GarageMembership,
    GaragePhoto,
    GarageQuestion,
    GarageReview,
    GarageService,
    GarageWorkingHours,
    SavedGarage,
    ServiceCategory,
)


def _user(db_session: Session, role: Role = Role.CUSTOMER) -> User:
    user = User(
        email=f"user-{uuid.uuid4().hex[:8]}@example.az",
        password_hash=hash_password("correct horse battery"),
        full_name="Test User",
        role=role.value,
    )
    db_session.add(user)
    db_session.flush()
    return user


def _garage(**overrides: object) -> Garage:
    values: dict[str, object] = {
        "slug": f"garage-{uuid.uuid4().hex[:8]}",
        "name": "Test Garage",
        "address_line": "28 May küç. 12",
        "city": "Bakı",
        "latitude": Decimal("40.379100"),
        "longitude": Decimal("49.848600"),
    }
    values.update(overrides)
    return Garage(**values)


@pytest.fixture
def garage(db_session: Session) -> Garage:
    garage = _garage()
    db_session.add(garage)
    db_session.flush()
    return garage


def _assert_violates(db_session: Session, constraint: str) -> None:
    with pytest.raises(IntegrityError) as error:
        db_session.flush()
    assert constraint in str(error.value)
    db_session.rollback()


def test_categories_are_seeded_by_the_migration(db_session: Session) -> None:
    codes = db_session.scalars(select(ServiceCategory.code).order_by(ServiceCategory.position))
    assert list(codes) == [
        "DIAGNOSTICS",
        "ENGINE",
        "BRAKES",
        "SUSPENSION",
        "ELECTRICAL",
        "OIL_SERVICE",
        "TYRES",
        "BODYWORK",
        "AIR_CONDITIONING",
        "TRANSMISSION",
    ]


def test_new_garage_defaults(db_session: Session, garage: Garage) -> None:
    db_session.refresh(garage)
    assert garage.verification_status == "PENDING"
    assert garage.is_demo is False
    assert garage.is_accepting_requests is True
    assert garage.service_radius_km == Decimal("15.0")


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("slug", "Bad Slug", "ck_garages_slug_format"),
        ("slug", "trailing-", "ck_garages_slug_format"),
        ("name", "", "ck_garages_name_not_empty"),
        ("verification_status", "APPROVED", "ck_garages_status_valid"),
        ("service_radius_km", Decimal(0), "ck_garages_service_radius_positive"),
        # Outside Azerbaijan: Tbilisi, Tehran, Moscow.
        ("longitude", Decimal("44.400000"), "ck_garages_longitude_in_azerbaijan"),
        ("latitude", Decimal("35.689200"), "ck_garages_latitude_in_azerbaijan"),
        ("latitude", Decimal("55.755800"), "ck_garages_latitude_in_azerbaijan"),
    ],
)
def test_garage_check_constraints(
    db_session: Session, field: str, value: object, constraint: str
) -> None:
    db_session.add(_garage(**{field: value}))
    _assert_violates(db_session, constraint)


def test_slug_is_unique(db_session: Session, garage: Garage) -> None:
    db_session.add(_garage(slug=garage.slug))
    _assert_violates(db_session, "uq_garages_slug")


def test_working_hours_rules(db_session: Session, garage: Garage) -> None:
    db_session.add(
        GarageWorkingHours(garage_id=garage.id, weekday=0, opens_at=time(9), closes_at=time(18))
    )
    db_session.flush()

    db_session.add(
        GarageWorkingHours(garage_id=garage.id, weekday=7, opens_at=time(9), closes_at=time(18))
    )
    _assert_violates(db_session, "ck_garage_working_hours_weekday_valid")

    db_session.add(
        GarageWorkingHours(garage_id=garage.id, weekday=1, opens_at=time(18), closes_at=time(9))
    )
    _assert_violates(db_session, "ck_garage_working_hours_closes_after_opens")


def test_one_hours_row_per_weekday(db_session: Session, garage: Garage) -> None:
    db_session.add(
        GarageWorkingHours(garage_id=garage.id, weekday=2, opens_at=time(9), closes_at=time(13))
    )
    db_session.flush()
    db_session.add(
        GarageWorkingHours(garage_id=garage.id, weekday=2, opens_at=time(14), closes_at=time(18))
    )
    _assert_violates(db_session, "pk_garage_working_hours")


def test_service_price_cannot_be_negative(db_session: Session, garage: Garage) -> None:
    category = db_session.scalars(select(ServiceCategory).limit(1)).one()
    db_session.add(
        GarageService(garage_id=garage.id, service_category_id=category.id, price_from=-1)
    )
    _assert_violates(db_session, "ck_garage_services_price_from_non_negative")


def test_photo_positions_are_unique_per_garage(db_session: Session, garage: Garage) -> None:
    db_session.add(GaragePhoto(garage_id=garage.id, url="/a.svg", alt="A", position=0))
    db_session.flush()
    db_session.add(GaragePhoto(garage_id=garage.id, url="/b.svg", alt="B", position=0))
    _assert_violates(db_session, "uq_garage_photos_garage_id")


def test_membership_role_and_uniqueness(db_session: Session, garage: Garage) -> None:
    staff = _user(db_session, Role.GARAGE_STAFF)
    db_session.add(GarageMembership(user_id=staff.id, garage_id=garage.id, role="OWNER"))
    db_session.flush()

    db_session.add(GarageMembership(user_id=staff.id, garage_id=garage.id, role="STAFF"))
    _assert_violates(db_session, "uq_garage_memberships_user_id")

    db_session.add(GarageMembership(user_id=_user(db_session).id, garage_id=garage.id, role="BOSS"))
    _assert_violates(db_session, "ck_garage_memberships_role_valid")


@pytest.mark.parametrize("rating", [0, 6])
def test_review_rating_range(db_session: Session, garage: Garage, rating: int) -> None:
    db_session.add(
        GarageReview(garage_id=garage.id, author_name="Demo", is_demo=True, rating=rating)
    )
    _assert_violates(db_session, "ck_garage_reviews_rating_range")


def test_demo_and_real_reviews_need_the_right_author(db_session: Session, garage: Garage) -> None:
    author = _user(db_session)
    # Valid: a demo review with a fictional name, and a real review with a user.
    db_session.add(
        GarageReview(garage_id=garage.id, author_name="Aysel M.", is_demo=True, rating=5)
    )
    db_session.add(GarageReview(garage_id=garage.id, author_id=author.id, rating=4))
    db_session.flush()

    for bad in (
        GarageReview(garage_id=garage.id, is_demo=True, rating=5),  # demo without a name
        GarageReview(
            garage_id=garage.id, author_id=author.id, is_demo=True, author_name="X", rating=5
        ),
        GarageReview(garage_id=garage.id, rating=5),  # real without an author
        GarageReview(garage_id=garage.id, author_id=author.id, author_name="X", rating=5),
    ):
        db_session.add(bad)
        _assert_violates(db_session, "ck_garage_reviews_author_matches_demo_flag")


def test_question_answer_must_be_complete(db_session: Session, garage: Garage) -> None:
    asker = _user(db_session)
    staff = _user(db_session, Role.GARAGE_STAFF)
    now = datetime.now(UTC)

    db_session.add(GarageQuestion(garage_id=garage.id, author_id=asker.id, question="Open Sunday?"))
    db_session.add(
        GarageQuestion(
            garage_id=garage.id,
            author_id=asker.id,
            question="Do you fix AC?",
            answer="Yes.",
            answered_by=staff.id,
            answered_at=now,
        )
    )
    db_session.flush()

    for bad in (
        {"answer": "Yes."},  # no who/when
        {"answer": "", "answered_by": staff.id, "answered_at": now},  # empty answer
        {"answered_by": staff.id, "answered_at": now},  # no answer text
    ):
        db_session.add(
            GarageQuestion(garage_id=garage.id, author_id=asker.id, question="Q?", **bad)
        )
        _assert_violates(db_session, "ck_garage_questions_answer_complete")

    db_session.add(GarageQuestion(garage_id=garage.id, author_id=asker.id, question=""))
    _assert_violates(db_session, "ck_garage_questions_question_not_empty")


def test_saving_a_garage_twice_is_refused(db_session: Session, garage: Garage) -> None:
    user = _user(db_session)
    db_session.add(SavedGarage(user_id=user.id, garage_id=garage.id))
    db_session.flush()
    db_session.add(SavedGarage(user_id=user.id, garage_id=garage.id))
    _assert_violates(db_session, "pk_saved_garages")


def test_deleting_a_garage_removes_its_child_rows(db_session: Session, garage: Garage) -> None:
    user = _user(db_session)
    category = db_session.scalars(select(ServiceCategory).limit(1)).one()
    db_session.add_all(
        [
            GarageWorkingHours(
                garage_id=garage.id, weekday=0, opens_at=time(9), closes_at=time(18)
            ),
            GarageService(garage_id=garage.id, service_category_id=category.id, price_from=2000),
            GaragePhoto(garage_id=garage.id, url="/a.svg", alt="A", position=0),
            GarageReview(garage_id=garage.id, author_name="Demo", is_demo=True, rating=5),
            GarageQuestion(garage_id=garage.id, author_id=user.id, question="Q?"),
            SavedGarage(user_id=user.id, garage_id=garage.id),
        ]
    )
    db_session.flush()

    db_session.delete(garage)
    db_session.flush()
    db_session.expire_all()

    for model in (
        GarageWorkingHours,
        GarageService,
        GaragePhoto,
        GarageReview,
        GarageQuestion,
        SavedGarage,
    ):
        assert db_session.scalars(select(model).where(model.garage_id == garage.id)).first() is None
