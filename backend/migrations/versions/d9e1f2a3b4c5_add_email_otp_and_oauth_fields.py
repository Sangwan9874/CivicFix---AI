"""add_email_otp_and_oauth_fields

Revision ID: d9e1f2a3b4c5
Revises: c4e8a1d9f012
Create Date: 2026-12-06 01:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d9e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "c4e8a1d9f012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add email_verified + google_sub to users and create email_otps table."""
    op.add_column(
        "users",
        sa.Column(
            "email_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "users",
        sa.Column("google_sub", sa.String(length=255), nullable=True),
    )
    op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])

    op.create_table(
        "email_otps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose in ('login', 'register', 'reset')",
            name="valid_email_otp_purpose",
        ),
        sa.CheckConstraint("attempts >= 0", name="non_negative_otp_attempts"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_otps_email", "email_otps", ["email"], unique=False)
    op.create_index(
        "ix_email_otps_email_purpose_created",
        "email_otps",
        [sa.text("lower(email)"), "purpose", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop email_otps table and remove email_verified + google_sub from users."""
    op.drop_index("ix_email_otps_email_purpose_created", table_name="email_otps")
    op.drop_index("ix_email_otps_email", table_name="email_otps")
    op.drop_table("email_otps")
    op.drop_constraint("uq_users_google_sub", "users", type_="unique")
    op.drop_column("users", "google_sub")
    op.drop_column("users", "email_verified")
