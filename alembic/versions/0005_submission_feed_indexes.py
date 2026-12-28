"""Add composite keyset indexes for cursor-paginated submission feed.

Revision ID: 0005_submission_feed_indexes
Revises: 0004_scheduled_jobs
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_submission_feed_indexes"
down_revision: str | None = "0004_scheduled_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_submissions_submitted_id",
        "submissions",
        [sa.text("submitted_at DESC"), sa.text("id DESC")],
    )
    op.create_index(
        "ix_submissions_user_submitted_id",
        "submissions",
        ["user_id", sa.text("submitted_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_submissions_user_submitted_id", table_name="submissions")
    op.drop_index("ix_submissions_submitted_id", table_name="submissions")
