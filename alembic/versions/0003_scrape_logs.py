"""Add scrape_logs table for superadmin audit and crawler observability.

Revision ID: 0003_scrape_logs
Revises: 0002_plan_all_members
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_scrape_logs"
down_revision: str | None = "0002_plan_all_members"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "scrape_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("target", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("summary", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("detail_json", JSONType, nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scrape_logs_category", "scrape_logs", ["category"])
    op.create_index("ix_scrape_logs_platform", "scrape_logs", ["platform"])
    op.create_index("ix_scrape_logs_status", "scrape_logs", ["status"])
    op.create_index("ix_scrape_logs_created_at", "scrape_logs", ["created_at"])
    op.create_index("ix_scrape_logs_category_status", "scrape_logs", ["category", "status"])


def downgrade() -> None:
    op.drop_table("scrape_logs")
