"""Add real email verification, terms consent, and user_usage_logs table.

Revision ID: 0002_email_verification_and_usage
Revises: 0001_initial_schema
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_email_verification_and_usage"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("verification_code_hash", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("verification_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("terms_accepted", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "user_usage_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("video_duration_sec", sa.Float(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_usage_logs_user_id", "user_usage_logs", ["user_id"])
    op.create_index("ix_user_usage_logs_job_id", "user_usage_logs", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_user_usage_logs_job_id", table_name="user_usage_logs")
    op.drop_index("ix_user_usage_logs_user_id", table_name="user_usage_logs")
    op.drop_table("user_usage_logs")
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "terms_accepted")
    op.drop_column("users", "verification_expires_at")
    op.drop_column("users", "verification_code_hash")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email_verified")
