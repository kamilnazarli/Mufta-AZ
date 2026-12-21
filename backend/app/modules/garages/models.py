"""Persistence models for garages. Other modules must not import these."""

import uuid
from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.geo import AZ_LAT_MAX, AZ_LAT_MIN, AZ_LON_MAX, AZ_LON_MIN
from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.garages.domain import (
    ANSWER_MAX_LENGTH,
    HIDE_REASON_MAX_LENGTH,
    NAME_MAX_LENGTH,
    QUESTION_MAX_LENGTH,
    RATING_MAX,
    RATING_MIN,
    REVIEW_COMMENT_MAX_LENGTH,
    SLUG_MAX_LENGTH,
    SLUG_PATTERN,
    MembershipRole,
    VerificationStatus,
)


def _in(column: str, values: type[VerificationStatus] | type[MembershipRole]) -> str:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({allowed})"


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ServiceCategory(UUIDPrimaryKey, Base):
    """Reference data (seeded by migration, admin-managed later)."""

    __tablename__ = "service_categories"
    __table_args__ = (CheckConstraint("code ~ '^[A-Z][A-Z_]*$'", name="code_format"),)

    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name_en: Mapped[str] = mapped_column(String(80), nullable=False)
    name_az: Mapped[str] = mapped_column(String(80), nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class Garage(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "garages"
    __table_args__ = (
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_format"),
        CheckConstraint("name <> ''", name="name_not_empty"),
        # Locations must be in Azerbaijan (owner decision; rectangle check).
        CheckConstraint(
            f"latitude BETWEEN {AZ_LAT_MIN} AND {AZ_LAT_MAX}", name="latitude_in_azerbaijan"
        ),
        CheckConstraint(
            f"longitude BETWEEN {AZ_LON_MIN} AND {AZ_LON_MAX}", name="longitude_in_azerbaijan"
        ),
        CheckConstraint("service_radius_km > 0", name="service_radius_positive"),
        CheckConstraint(_in("verification_status", VerificationStatus), name="status_valid"),
    )

    slug: Mapped[str] = mapped_column(String(SLUG_MAX_LENGTH), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Business contacts: only admins and the garage see them (owner decision, 2026-12-21).
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address_line: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district: Mapped[str | None] = mapped_column(String(80), nullable=True)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    service_radius_km: Mapped[Decimal] = mapped_column(
        Numeric(5, 1), nullable=False, server_default="15"
    )
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=VerificationStatus.PENDING.value
    )
    # Fictional garages for development; never presented as verified businesses.
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    is_accepting_requests: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=true()
    )


class GarageWorkingHours(Base):
    """One opening window per weekday (0 = Monday), Baku time. No row = closed."""

    __tablename__ = "garage_working_hours"
    __table_args__ = (
        PrimaryKeyConstraint("garage_id", "weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_valid"),
        CheckConstraint("closes_at > opens_at", name="closes_after_opens"),
    )

    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False
    )
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    opens_at: Mapped[time] = mapped_column(Time, nullable=False)
    closes_at: Mapped[time] = mapped_column(Time, nullable=False)


class GarageService(Base):
    """A service category the garage offers, with an optional "from" price."""

    __tablename__ = "garage_services"
    __table_args__ = (
        PrimaryKeyConstraint("garage_id", "service_category_id"),
        CheckConstraint("price_from IS NULL OR price_from >= 0", name="price_from_non_negative"),
        CheckConstraint("currency = 'AZN'", name="currency_azn"),
    )

    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False
    )
    service_category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Qəpik (1 AZN = 100 qəpik); None = price on request.
    price_from: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="AZN")


class GaragePhoto(UUIDPrimaryKey, Base):
    __tablename__ = "garage_photos"
    __table_args__ = (UniqueConstraint("garage_id", "position"),)

    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Static demo images only; photos a real garage uploads are `attachments`.
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    alt: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class GarageMembership(UUIDPrimaryKey, Base):
    __tablename__ = "garage_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "garage_id"),
        CheckConstraint(_in("role", MembershipRole), name="role_valid"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = _created_at()


class GarageReview(UUIDPrimaryKey, Base):
    """A garage review.

    Demo reviews carry a fictional author name and no user. Real reviews have
    an author; those written through the app also link the completed booking
    (one review per booking, DESIGN.md §7.6).
    """

    __tablename__ = "garage_reviews"
    __table_args__ = (
        CheckConstraint(f"rating BETWEEN {RATING_MIN} AND {RATING_MAX}", name="rating_range"),
        CheckConstraint(
            "(is_demo AND author_id IS NULL AND author_name IS NOT NULL)"
            " OR (NOT is_demo AND author_id IS NOT NULL AND author_name IS NULL)",
            name="author_matches_demo_flag",
        ),
        CheckConstraint("booking_id IS NULL OR NOT is_demo", name="demo_has_no_booking"),
        CheckConstraint(
            "(hidden_at IS NULL) = (hidden_by_id IS NULL)"
            " AND (hidden_at IS NULL) = (hidden_reason IS NULL)",
            name="hidden_fields_together",
        ),
    )

    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    author_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bookings.id", ondelete="RESTRICT"), nullable=True, unique=True
    )
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(String(REVIEW_COMMENT_MAX_LENGTH), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    created_at: Mapped[datetime] = _created_at()
    # Admin moderation: a hidden review leaves the public list and the rating.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    hidden_reason: Mapped[str | None] = mapped_column(String(HIDE_REASON_MAX_LENGTH), nullable=True)


class GarageQuestion(UUIDPrimaryKey, Base):
    """A public question to a garage, answered by a member of that garage."""

    __tablename__ = "garage_questions"
    __table_args__ = (
        CheckConstraint("question <> ''", name="question_not_empty"),
        CheckConstraint(
            "(answer IS NULL AND answered_by IS NULL AND answered_at IS NULL)"
            " OR (answer IS NOT NULL AND answer <> '' AND answered_by IS NOT NULL"
            " AND answered_at IS NOT NULL)",
            name="answer_complete",
        ),
    )

    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question: Mapped[str] = mapped_column(String(QUESTION_MAX_LENGTH), nullable=False)
    answer: Mapped[str | None] = mapped_column(String(ANSWER_MAX_LENGTH), nullable=True)
    answered_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = _created_at()


class SavedGarage(Base):
    __tablename__ = "saved_garages"
    __table_args__ = (PrimaryKeyConstraint("user_id", "garage_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = _created_at()
