"""Add official_login_id, sequence_counters, designation_configs, district short_code, and manual boundary status.

Revision ID: i5d6e7f8a9b0
Revises: h4c5d6e7f8a9
Create Date: 2026-12-07 23:25:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "i5d6e7f8a9b0"
down_revision = "h4c5d6e7f8a9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("districts", sa.Column("short_code", sa.String(10), nullable=True))

    op.add_column("official_profiles", sa.Column("official_login_id", sa.String(120), nullable=True))
    op.add_column("official_profiles", sa.Column("mobile_number", sa.String(20), nullable=True))
    op.add_column("official_profiles", sa.Column("external_employee_id", sa.String(80), nullable=True))
    op.add_column("official_profiles", sa.Column("state_code", sa.String(10), nullable=True))
    op.add_column("official_profiles", sa.Column("district_code", sa.String(10), nullable=True))
    op.create_index("ix_official_profiles_official_login_id", "official_profiles", ["official_login_id"], unique=True)

    op.create_table(
        "designation_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="designation_name_not_blank"),
    )
    op.create_index("ix_designation_configs_name", "designation_configs", ["name"])
    op.create_index("ix_designation_configs_is_active", "designation_configs", ["is_active"])

    op.create_table(
        "sequence_counters",
        sa.Column("scope_key", sa.String(120), primary_key=True),
        sa.Column("next_value", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.alter_column("jurisdiction_boundaries", "verification_status", type_=sa.String(50), existing_type=sa.String(30))
    op.execute("ALTER TABLE jurisdiction_boundaries DROP CONSTRAINT IF EXISTS ck_jurisdiction_boundaries_boundary_verification_status_valid")
    op.execute("ALTER TABLE jurisdiction_boundaries DROP CONSTRAINT IF EXISTS boundary_verification_status_valid")
    op.create_check_constraint(
        "boundary_verification_status_valid",
        "jurisdiction_boundaries",
        "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'OUTDATED', 'NEEDS_REVIEW', 'DEMO_ONLY', 'MANUALLY_DEFINED_PENDING_VERIFICATION')",
    )


def downgrade() -> None:
    op.alter_column("jurisdiction_boundaries", "verification_status", type_=sa.String(50), existing_type=sa.String(30))
    op.execute("ALTER TABLE jurisdiction_boundaries DROP CONSTRAINT IF EXISTS ck_jurisdiction_boundaries_boundary_verification_status_valid")
    op.execute("ALTER TABLE jurisdiction_boundaries DROP CONSTRAINT IF EXISTS boundary_verification_status_valid")
    op.create_check_constraint(
        "boundary_verification_status_valid",
        "jurisdiction_boundaries",
        "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'OUTDATED', 'NEEDS_REVIEW', 'DEMO_ONLY')",
    )
    op.drop_table("sequence_counters")
    op.drop_table("designation_configs")
    op.drop_index("ix_official_profiles_official_login_id", table_name="official_profiles")
    op.drop_column("official_profiles", "district_code")
    op.drop_column("official_profiles", "state_code")
    op.drop_column("official_profiles", "external_employee_id")
    op.drop_column("official_profiles", "mobile_number")
    op.drop_column("official_profiles", "official_login_id")
    op.drop_column("districts", "short_code")
