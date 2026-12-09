"""add_jurisdictions_officials_and_routing

Revision ID: e1f2a3b4c5d6
Revises: d9e1f2a3b4c5
Create Date: 2026-12-07 16:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "d9e1f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create jurisdiction, boundary, official profile, assignment, audit tables and extend users/reports."""
    op.create_table(
        "jurisdictions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("authority_type", sa.String(length=50), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=100), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("ward_or_zone", sa.String(length=100), nullable=True),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("hierarchy_level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("priority", sa.Integer(), server_default="100", nullable=False),
        sa.Column("color_hex", sa.String(length=20), server_default="#059669", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="jurisdiction_name_not_blank"),
        sa.CheckConstraint("btrim(code) <> ''", name="jurisdiction_code_not_blank"),
        sa.CheckConstraint(
            "authority_type IN ('municipal_corporation', 'municipal_council', "
            "'municipal_committee', 'ward', 'zone', 'other')",
            name="jurisdiction_authority_type_valid",
        ),
        sa.CheckConstraint("hierarchy_level >= 1", name="jurisdiction_hierarchy_level_positive"),
        sa.ForeignKeyConstraint(["parent_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_jurisdictions_authority_type", "jurisdictions", ["authority_type"], unique=False)
    op.create_index("ix_jurisdictions_city", "jurisdictions", ["city"], unique=False)
    op.create_index("ix_jurisdictions_code", "jurisdictions", ["code"], unique=True)
    op.create_index("ix_jurisdictions_is_active", "jurisdictions", ["is_active"], unique=False)
    op.create_index("ix_jurisdictions_parent_id", "jurisdictions", ["parent_id"], unique=False)
    op.create_index("ix_jurisdictions_state", "jurisdictions", ["state"], unique=False)

    op.create_table(
        "jurisdiction_boundaries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("geojson", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("min_lat", sa.Double(), nullable=False),
        sa.Column("max_lat", sa.Double(), nullable=False),
        sa.Column("min_lng", sa.Double(), nullable=False),
        sa.Column("max_lng", sa.Double(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version >= 1", name="boundary_version_positive"),
        sa.CheckConstraint("min_lat BETWEEN -90 AND 90", name="boundary_min_lat_range"),
        sa.CheckConstraint("max_lat BETWEEN -90 AND 90", name="boundary_max_lat_range"),
        sa.CheckConstraint("min_lng BETWEEN -180 AND 180", name="boundary_min_lng_range"),
        sa.CheckConstraint("max_lng BETWEEN -180 AND 180", name="boundary_max_lng_range"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("jurisdiction_id", "version", name="uq_boundary_jurisdiction_version"),
    )
    op.create_index("ix_jurisdiction_boundaries_is_active", "jurisdiction_boundaries", ["is_active"], unique=False)
    op.create_index("ix_jurisdiction_boundaries_jurisdiction_id", "jurisdiction_boundaries", ["jurisdiction_id"], unique=False)
    op.create_index("ix_jurisdiction_boundaries_max_lat", "jurisdiction_boundaries", ["max_lat"], unique=False)
    op.create_index("ix_jurisdiction_boundaries_max_lng", "jurisdiction_boundaries", ["max_lng"], unique=False)
    op.create_index("ix_jurisdiction_boundaries_min_lat", "jurisdiction_boundaries", ["min_lat"], unique=False)
    op.create_index("ix_jurisdiction_boundaries_min_lng", "jurisdiction_boundaries", ["min_lng"], unique=False)

    op.create_table(
        "official_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("employee_id", sa.String(length=80), nullable=False),
        sa.Column("designation", sa.String(length=120), nullable=False),
        sa.Column("department", sa.String(length=150), nullable=True),
        sa.Column("primary_jurisdiction_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_by_admin_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by_admin_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["primary_jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("employee_id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_official_profiles_employee_id", "official_profiles", ["employee_id"], unique=True)
    op.create_index("ix_official_profiles_primary_jurisdiction_id", "official_profiles", ["primary_jurisdiction_id"], unique=False)
    op.create_index("ix_official_profiles_user_id", "official_profiles", ["user_id"], unique=True)

    op.create_table(
        "official_jurisdiction_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("jurisdiction_id", sa.Uuid(), nullable=False),
        sa.Column("include_children", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("assigned_by_admin_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_by_admin_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["jurisdiction_id"], ["jurisdictions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "jurisdiction_id", name="uq_official_jurisdiction"),
    )
    op.create_index("ix_official_jurisdiction_assignments_is_active", "official_jurisdiction_assignments", ["is_active"], unique=False)
    op.create_index("ix_official_jurisdiction_assignments_jurisdiction_id", "official_jurisdiction_assignments", ["jurisdiction_id"], unique=False)
    op.create_index("ix_official_jurisdiction_assignments_user_id", "official_jurisdiction_assignments", ["user_id"], unique=False)

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=60), nullable=False),
        sa.Column("target_id", sa.String(length=80), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"], unique=False)
    op.create_index("ix_admin_audit_logs_actor_user_id", "admin_audit_logs", ["actor_user_id"], unique=False)
    op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"], unique=False)
    op.create_index("ix_admin_audit_logs_target_id", "admin_audit_logs", ["target_id"], unique=False)
    op.create_index("ix_admin_audit_logs_target_type", "admin_audit_logs", ["target_type"], unique=False)

    op.add_column("users", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), server_default=sa.false(), nullable=False))

    op.add_column("reports", sa.Column("jurisdiction_id", sa.Uuid(), nullable=True))
    op.add_column("reports", sa.Column("boundary_version_id", sa.Uuid(), nullable=True))
    op.add_column(
        "reports",
        sa.Column("routing_status", sa.String(length=30), server_default="JURISDICTION_UNMAPPED", nullable=False),
    )
    op.add_column("reports", sa.Column("routing_notes", sa.String(length=500), nullable=True))
    op.create_foreign_key(
        "fk_reports_jurisdiction_id",
        "reports",
        "jurisdictions",
        ["jurisdiction_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_reports_boundary_version_id",
        "reports",
        "jurisdiction_boundaries",
        ["boundary_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_reports_jurisdiction_id", "reports", ["jurisdiction_id"], unique=False)
    op.create_index("ix_reports_routing_status", "reports", ["routing_status"], unique=False)


def downgrade() -> None:
    """Drop jurisdiction routing columns and tables."""
    op.drop_index("ix_reports_routing_status", table_name="reports")
    op.drop_index("ix_reports_jurisdiction_id", table_name="reports")
    op.drop_constraint("fk_reports_boundary_version_id", "reports", type_="foreignkey")
    op.drop_constraint("fk_reports_jurisdiction_id", "reports", type_="foreignkey")
    op.drop_column("reports", "routing_notes")
    op.drop_column("reports", "routing_status")
    op.drop_column("reports", "boundary_version_id")
    op.drop_column("reports", "jurisdiction_id")

    op.drop_column("users", "must_change_password")
    op.drop_column("users", "is_active")

    op.drop_table("admin_audit_logs")
    op.drop_table("official_jurisdiction_assignments")
    op.drop_table("official_profiles")
    op.drop_table("jurisdiction_boundaries")
    op.drop_table("jurisdictions")
