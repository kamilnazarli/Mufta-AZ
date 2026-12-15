"""Community: posts, comments, likes and reports (DESIGN.md §1.1, 2026-12-15)

Revision ID: a498491881f8
Revises: 30eb66283d5a
Create Date: 2026-12-15 11:12:30.044504

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a498491881f8"
down_revision: str | None = "30eb66283d5a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "community_posts",
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("author_role", sa.String(length=20), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("car_make", sa.String(length=60), nullable=True),
        sa.Column("car_model", sa.String(length=60), nullable=True),
        sa.Column("car_year", sa.SmallInteger(), nullable=True),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hidden_by_id", sa.Uuid(), nullable=True),
        sa.Column("hidden_reason", sa.String(length=500), nullable=True),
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
            "author_role IN ('CUSTOMER', 'GARAGE_STAFF')",
            name=op.f("ck_community_posts_author_role_valid"),
        ),
        sa.CheckConstraint(
            "title <> '' AND body <> ''", name=op.f("ck_community_posts_text_not_empty")
        ),
        sa.CheckConstraint(
            "(hidden_at IS NULL) = (hidden_by_id IS NULL)"
            " AND (hidden_at IS NULL) = (hidden_reason IS NULL)",
            name=op.f("ck_community_posts_hidden_fields_together"),
        ),
        sa.CheckConstraint(
            "car_year IS NULL OR car_year >= 1950", name=op.f("ck_community_posts_car_year_min")
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_community_posts_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["service_categories.id"],
            name=op.f("fk_community_posts_category_id_service_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["hidden_by_id"],
            ["users.id"],
            name=op.f("fk_community_posts_hidden_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_posts")),
    )
    op.create_index(
        op.f("ix_community_posts_author_id"), "community_posts", ["author_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_posts_category_id"), "community_posts", ["category_id"], unique=False
    )
    op.create_index(
        "ix_community_posts_created_at",
        "community_posts",
        [sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "community_comments",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("author_role", sa.String(length=20), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hidden_by_id", sa.Uuid(), nullable=True),
        sa.Column("hidden_reason", sa.String(length=500), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "author_role IN ('CUSTOMER', 'GARAGE_STAFF')",
            name=op.f("ck_community_comments_author_role_valid"),
        ),
        sa.CheckConstraint("body <> ''", name=op.f("ck_community_comments_body_not_empty")),
        sa.CheckConstraint(
            "(hidden_at IS NULL) = (hidden_by_id IS NULL)"
            " AND (hidden_at IS NULL) = (hidden_reason IS NULL)",
            name=op.f("ck_community_comments_hidden_fields_together"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_community_comments_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["hidden_by_id"],
            ["users.id"],
            name=op.f("fk_community_comments_hidden_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_comments_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_comments")),
    )
    op.create_index(
        op.f("ix_community_comments_author_id"), "community_comments", ["author_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_comments_post_id"), "community_comments", ["post_id"], unique=False
    )
    op.create_table(
        "community_likes",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_likes_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_community_likes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("post_id", "user_id", name=op.f("pk_community_likes")),
    )
    op.create_index(
        op.f("ix_community_likes_user_id"), "community_likes", ["user_id"], unique=False
    )
    op.create_table(
        "community_reports",
        sa.Column("post_id", sa.Uuid(), nullable=True),
        sa.Column("comment_id", sa.Uuid(), nullable=True),
        sa.Column("reporter_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolution", sa.String(length=10), nullable=True),
        sa.Column("resolved_by_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(status = 'OPEN') = (resolution IS NULL)"
            " AND (status = 'OPEN') = (resolved_at IS NULL)"
            " AND (status = 'OPEN') = (resolved_by_id IS NULL)",
            name=op.f("ck_community_reports_resolution_matches_status"),
        ),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution IN ('HIDE', 'DISMISS')",
            name=op.f("ck_community_reports_resolution_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'RESOLVED')", name=op.f("ck_community_reports_status_valid")
        ),
        sa.CheckConstraint(
            "(post_id IS NULL) <> (comment_id IS NULL)",
            name=op.f("ck_community_reports_one_target"),
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["community_comments.id"],
            name=op.f("fk_community_reports_comment_id_community_comments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_reports_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name=op.f("fk_community_reports_reporter_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by_id"],
            ["users.id"],
            name=op.f("fk_community_reports_resolved_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_reports")),
    )
    op.create_index(
        op.f("ix_community_reports_comment_id"), "community_reports", ["comment_id"], unique=False
    )
    op.create_index(
        "ix_community_reports_open",
        "community_reports",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.create_index(
        op.f("ix_community_reports_post_id"), "community_reports", ["post_id"], unique=False
    )
    op.create_index(
        "uq_community_reports_reporter_comment",
        "community_reports",
        ["reporter_id", "comment_id"],
        unique=True,
        postgresql_where=sa.text("comment_id IS NOT NULL"),
    )
    op.create_index(
        "uq_community_reports_reporter_post",
        "community_reports",
        ["reporter_id", "post_id"],
        unique=True,
        postgresql_where=sa.text("post_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_community_reports_reporter_post",
        table_name="community_reports",
        postgresql_where=sa.text("post_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_community_reports_reporter_comment",
        table_name="community_reports",
        postgresql_where=sa.text("comment_id IS NOT NULL"),
    )
    op.drop_index(op.f("ix_community_reports_post_id"), table_name="community_reports")
    op.drop_index(
        "ix_community_reports_open",
        table_name="community_reports",
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.drop_index(op.f("ix_community_reports_comment_id"), table_name="community_reports")
    op.drop_table("community_reports")
    op.drop_index(op.f("ix_community_likes_user_id"), table_name="community_likes")
    op.drop_table("community_likes")
    op.drop_index(op.f("ix_community_comments_post_id"), table_name="community_comments")
    op.drop_index(op.f("ix_community_comments_author_id"), table_name="community_comments")
    op.drop_table("community_comments")
    op.drop_index("ix_community_posts_created_at", table_name="community_posts")
    op.drop_index(op.f("ix_community_posts_category_id"), table_name="community_posts")
    op.drop_index(op.f("ix_community_posts_author_id"), table_name="community_posts")
    op.drop_table("community_posts")
