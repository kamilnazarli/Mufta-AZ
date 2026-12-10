"""Create vehicles (vehicles module).

Revision ID: 50e94c1cd4df
Revises: 75d4bc4d44b5
Create Date: 2026-12-10 22:59:21.839228

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "50e94c1cd4df"
down_revision: str | None = "75d4bc4d44b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vehicles",
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("make", sa.String(length=60), nullable=False),
        sa.Column("model", sa.String(length=60), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("fuel_type", sa.String(length=20), nullable=True),
        sa.Column("transmission", sa.String(length=20), nullable=True),
        sa.Column("plate_number", sa.String(length=15), nullable=True),
        sa.Column("vin", sa.String(length=17), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "fuel_type IS NULL OR fuel_type IN "
            "('PETROL', 'DIESEL', 'HYBRID', 'ELECTRIC', 'LPG', 'OTHER')",
            name=op.f("ck_vehicles_fuel_type_valid"),
        ),
        sa.CheckConstraint("make <> ''", name=op.f("ck_vehicles_make_not_empty")),
        sa.CheckConstraint("model <> ''", name=op.f("ck_vehicles_model_not_empty")),
        sa.CheckConstraint(
            "plate_number IS NULL OR (plate_number <> '' AND plate_number = upper(plate_number))",
            name=op.f("ck_vehicles_plate_number_normalized"),
        ),
        sa.CheckConstraint(
            "transmission IS NULL OR transmission IN ('MANUAL', 'AUTOMATIC', 'OTHER')",
            name=op.f("ck_vehicles_transmission_valid"),
        ),
        sa.CheckConstraint(
            "vin IS NULL OR vin ~ '^[A-HJ-NPR-Z0-9]{17}$'", name=op.f("ck_vehicles_vin_format")
        ),
        sa.CheckConstraint("year >= 1950", name=op.f("ck_vehicles_year_min")),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_vehicles_owner_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicles")),
    )
    op.create_index(op.f("ix_vehicles_owner_id"), "vehicles", ["owner_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_vehicles_owner_id"), table_name="vehicles")
    op.drop_table("vehicles")
