"""Persistence models for repair requests and quotations. Other modules must not import these."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.geo import AZ_LAT_MAX, AZ_LAT_MIN, AZ_LON_MAX, AZ_LON_MIN
from app.db.base import Base
from app.db.mixins import Timestamps, UUIDPrimaryKey
from app.modules.repair_requests.domain import (
    ADDRESS_MAX_LENGTH,
    APPOINTMENT_OPTIONS_MAX,
    DISTRICT_MAX_LENGTH,
    ITEM_DESCRIPTION_MAX_LENGTH,
    TITLE_MAX_LENGTH,
    ItemKind,
    PriceType,
    QuotationStatus,
    RequestStatus,
)

_Enum = type[RequestStatus] | type[QuotationStatus] | type[ItemKind] | type[PriceType]


def _in(column: str, values: _Enum) -> str:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({allowed})"


class RepairRequest(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "repair_requests"
    __table_args__ = (
        CheckConstraint(_in("status", RequestStatus), name="status_valid"),
        CheckConstraint("title <> ''", name="title_not_empty"),
        CheckConstraint("symptoms <> ''", name="symptoms_not_empty"),
        CheckConstraint("district <> ''", name="district_not_empty"),
        CheckConstraint(
            f"latitude BETWEEN {AZ_LAT_MIN} AND {AZ_LAT_MAX}"
            f" AND longitude BETWEEN {AZ_LON_MIN} AND {AZ_LON_MAX}",
            name="location_in_azerbaijan",
        ),
        CheckConstraint(
            "(status = 'CANCELLED') = (cancelled_at IS NOT NULL)", name="cancelled_at_matches"
        ),
        Index("ix_repair_requests_customer_created", "customer_id", "created_at"),
    )

    # Business records: users, vehicles and categories they refer to are never cascade-deleted.
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    service_category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("service_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH), nullable=False)
    symptoms: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    district: Mapped[str] = mapped_column(String(DISTRICT_MAX_LENGTH), nullable=False)
    # Exact address: shown to the booked garage only.
    address_details: Mapped[str | None] = mapped_column(String(ADDRESS_MAX_LENGTH), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=RequestStatus.OPEN.value
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RepairRequestRecipient(Base):
    """A garage the customer chose to send the request to."""

    __tablename__ = "repair_request_recipients"
    __table_args__ = (PrimaryKeyConstraint("repair_request_id", "garage_id"),)

    repair_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repair_requests.id", ondelete="CASCADE"), nullable=False
    )
    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Quotation(UUIDPrimaryKey, Timestamps, Base):
    """A garage's itemized offer. Immutable once submitted; only its status changes."""

    __tablename__ = "quotations"
    __table_args__ = (
        CheckConstraint(_in("status", QuotationStatus), name="status_valid"),
        CheckConstraint(_in("price_type", PriceType), name="price_type_valid"),
        CheckConstraint(
            "labor_total >= 0 AND parts_total >= 0 AND diagnostic_total >= 0",
            name="totals_not_negative",
        ),
        CheckConstraint(
            "total = labor_total + parts_total + diagnostic_total", name="total_is_sum"
        ),
        CheckConstraint("total > 0", name="total_positive"),
        CheckConstraint("currency = 'AZN'", name="currency_azn"),
        CheckConstraint("estimated_duration_hours > 0", name="duration_positive"),
        CheckConstraint(
            f"cardinality(appointment_options) <= {APPOINTMENT_OPTIONS_MAX}",
            name="appointment_options_max",
        ),
        # At most one live quote per garage per request.
        Index(
            "uq_quotations_live_per_garage",
            "repair_request_id",
            "garage_id",
            unique=True,
            postgresql_where=text("status IN ('SUBMITTED', 'ACCEPTED')"),
        ),
        # At most one accepted quote per request (DESIGN.md §7.3).
        Index(
            "uq_quotations_one_accepted",
            "repair_request_id",
            unique=True,
            postgresql_where=text("status = 'ACCEPTED'"),
        ),
        Index("ix_quotations_garage_created", "garage_id", "created_at"),
    )

    repair_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repair_requests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    garage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("garages.id", ondelete="RESTRICT"), nullable=False
    )
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=QuotationStatus.SUBMITTED.value
    )
    price_type: Mapped[str] = mapped_column(String(20), nullable=False)
    labor_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    parts_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    diagnostic_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="AZN")
    estimated_duration_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Up to 3 times the garage can start; the customer picks one when accepting.
    appointment_options: Mapped[list[datetime]] = mapped_column(
        ARRAY(DateTime(timezone=True)), nullable=False, server_default="{}"
    )
    # When it was withdrawn, accepted or not selected.
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class QuotationItem(UUIDPrimaryKey, Base):
    __tablename__ = "quotation_items"
    __table_args__ = (
        CheckConstraint(_in("kind", ItemKind), name="kind_valid"),
        CheckConstraint("description <> ''", name="description_not_empty"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),
        CheckConstraint("line_total >= 0", name="line_total_not_negative"),
    )

    quotation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(String(ITEM_DESCRIPTION_MAX_LENGTH), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    line_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
