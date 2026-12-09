"""Add Pan-India sub-districts, villages, multi-district links, department rules, and admin scopes.

Revision ID: g3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-12-07 19:40:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "g3b4c5d6e7f8"
down_revision = "f2a3b4c5d6e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sub_districts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("district_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("districts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("states.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("lgd_code", sa.String(20), nullable=True, unique=True),
        sa.Column("census_2011_code", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="sub_district_name_not_blank"),
    )
    op.create_index("ix_sub_districts_district_id", "sub_districts", ["district_id"])
    op.create_index("ix_sub_districts_state_id", "sub_districts", ["state_id"])
    op.create_index("ix_sub_districts_name", "sub_districts", ["name"])
    op.create_index("ix_sub_districts_lgd_code", "sub_districts", ["lgd_code"])
    op.create_index("ix_sub_districts_is_active", "sub_districts", ["is_active"])

    op.create_table(
        "villages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sub_district_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sub_districts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("district_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("districts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("states.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gram_panchayat_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jurisdictions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("lgd_code", sa.String(20), nullable=True, unique=True),
        sa.Column("census_2011_code", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="village_name_not_blank"),
    )
    op.create_index("ix_villages_sub_district_id", "villages", ["sub_district_id"])
    op.create_index("ix_villages_district_id", "villages", ["district_id"])
    op.create_index("ix_villages_state_id", "villages", ["state_id"])
    op.create_index("ix_villages_gram_panchayat_id", "villages", ["gram_panchayat_id"])
    op.create_index("ix_villages_lgd_code", "villages", ["lgd_code"])

    op.create_table(
        "jurisdiction_districts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("jurisdiction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jurisdictions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("district_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("districts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("jurisdiction_id", "district_id", name="uq_jurisdiction_district"),
    )
    op.create_index("ix_jurisdiction_districts_jurisdiction_id", "jurisdiction_districts", ["jurisdiction_id"])
    op.create_index("ix_jurisdiction_districts_district_id", "jurisdiction_districts", ["district_id"])

    op.drop_constraint("jurisdiction_authority_type_valid", "jurisdictions", type_="check")
    op.create_check_constraint(
        "jurisdiction_authority_type_valid",
        "jurisdictions",
        "authority_type IN ('municipal_corporation', 'municipal_council', 'municipality', "
        "'nagar_panchayat', 'gram_panchayat', 'block_panchayat', 'district_panchayat', "
        "'traditional_local_body', 'municipal_committee', 'cantonment_board', "
        "'town_panchayat', 'development_authority', 'district_authority', "
        "'state_authority', 'ward', 'zone', 'other')",
    )

    op.add_column("jurisdiction_boundaries", sa.Column("geometry_type", sa.String(30), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("validation_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("simplified_geojson", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_index(
        "ix_boundaries_routing_bbox",
        "jurisdiction_boundaries",
        ["is_active", "verification_status", "geometry_valid", "min_lat", "max_lat", "min_lng", "max_lng"],
    )

    op.create_table(
        "department_responsibility_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("jurisdiction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jurisdictions.id", ondelete="CASCADE"), nullable=True),
        sa.Column("state_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("states.id", ondelete="CASCADE"), nullable=True),
        sa.Column("authority_type", sa.String(50), nullable=True),
        sa.Column("issue_category", sa.String(40), nullable=False),
        sa.Column("asset_type", sa.String(60), nullable=True),
        sa.Column("department_name", sa.String(150), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("issue_category IN ('road_damage', 'garbage', 'streetlight', 'other')", name="dept_rule_issue_category_valid"),
        sa.CheckConstraint("btrim(department_name) <> ''", name="dept_rule_department_not_blank"),
    )
    op.create_index("ix_dept_rules_jurisdiction_id", "department_responsibility_rules", ["jurisdiction_id"])
    op.create_index("ix_dept_rules_state_id", "department_responsibility_rules", ["state_id"])
    op.create_index("ix_dept_rules_issue_category", "department_responsibility_rules", ["issue_category"])

    op.add_column("users", sa.Column("admin_scope", sa.String(20), nullable=False, server_default="national"))
    op.add_column("users", sa.Column("managed_state_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("states.id", ondelete="SET NULL"), nullable=True))
    op.add_column("users", sa.Column("managed_district_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("districts.id", ondelete="SET NULL"), nullable=True))
    op.create_check_constraint("user_admin_scope_valid", "users", "admin_scope IN ('national', 'state', 'district')")
    op.create_index("ix_users_managed_state_id", "users", ["managed_state_id"])
    op.create_index("ix_users_managed_district_id", "users", ["managed_district_id"])

    op.add_column("reports", sa.Column("assigned_department", sa.String(150), nullable=True))


def downgrade() -> None:
    op.drop_column("reports", "assigned_department")
    op.drop_index("ix_users_managed_district_id", table_name="users")
    op.drop_index("ix_users_managed_state_id", table_name="users")
    op.drop_constraint("user_admin_scope_valid", "users", type_="check")
    op.drop_column("users", "managed_district_id")
    op.drop_column("users", "managed_state_id")
    op.drop_column("users", "admin_scope")
    op.drop_table("department_responsibility_rules")
    op.drop_index("ix_boundaries_routing_bbox", table_name="jurisdiction_boundaries")
    op.drop_column("jurisdiction_boundaries", "simplified_geojson")
    op.drop_column("jurisdiction_boundaries", "validation_report")
    op.drop_column("jurisdiction_boundaries", "effective_to")
    op.drop_column("jurisdiction_boundaries", "effective_from")
    op.drop_column("jurisdiction_boundaries", "geometry_type")
    op.drop_constraint("jurisdiction_authority_type_valid", "jurisdictions", type_="check")
    op.create_check_constraint(
        "jurisdiction_authority_type_valid",
        "jurisdictions",
        "authority_type IN ('municipal_corporation', 'municipal_council', 'municipality', "
        "'nagar_panchayat', 'gram_panchayat', 'municipal_committee', 'cantonment_board', "
        "'town_panchayat', 'ward', 'zone', 'other')",
    )
    op.drop_table("jurisdiction_districts")
    op.drop_table("villages")
    op.drop_table("sub_districts")
