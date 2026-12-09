"""add_pan_india_hierarchy_and_boundary_verification

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-07 17:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create states, districts, data_sources and extend jurisdictions & boundaries."""
    op.create_table(
        "states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("state_type", sa.String(length=30), server_default="state", nullable=False),
        sa.Column("lgd_code", sa.String(length=20), nullable=True),
        sa.Column("iso_code", sa.String(length=10), nullable=True),
        sa.Column("source_name", sa.String(length=200), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="state_name_not_blank"),
        sa.CheckConstraint("state_type IN ('state', 'union_territory')", name="state_type_valid"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("iso_code"),
        sa.UniqueConstraint("lgd_code"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_states_is_active", "states", ["is_active"], unique=False)
    op.create_index("ix_states_lgd_code", "states", ["lgd_code"], unique=True)
    op.create_index("ix_states_name", "states", ["name"], unique=True)

    op.create_table(
        "districts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("state_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("lgd_code", sa.String(length=20), nullable=True),
        sa.Column("sub_district_or_tehsil", sa.String(length=150), nullable=True),
        sa.Column("source_name", sa.String(length=200), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="district_name_not_blank"),
        sa.ForeignKeyConstraint(["state_id"], ["states.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lgd_code"),
    )
    op.create_index("ix_districts_is_active", "districts", ["is_active"], unique=False)
    op.create_index("ix_districts_lgd_code", "districts", ["lgd_code"], unique=True)
    op.create_index("ix_districts_name", "districts", ["name"], unique=False)
    op.create_index("ix_districts_state_id", "districts", ["state_id"], unique=False)
    op.create_index(
        "uq_districts_state_name_lower",
        "districts",
        [sa.text("lower(name)"), "state_id"],
        unique=True,
    )

    op.create_table(
        "data_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("license_terms", sa.String(length=300), nullable=False),
        sa.Column("coverage_notes", sa.String(length=500), nullable=True),
        sa.Column("requires_manual_verification", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('official_government', 'state_gis', 'third_party')",
            name="data_source_type_valid",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_data_sources_name", "data_sources", ["name"], unique=True)

    # Extend jurisdictions
    op.add_column("jurisdictions", sa.Column("lgd_code", sa.String(length=30), nullable=True))
    op.add_column("jurisdictions", sa.Column("state_id", sa.Uuid(), nullable=True))
    op.add_column("jurisdictions", sa.Column("district_id", sa.Uuid(), nullable=True))
    op.add_column("jurisdictions", sa.Column("sub_district", sa.String(length=150), nullable=True))
    op.add_column("jurisdictions", sa.Column("source_id", sa.Uuid(), nullable=True))
    op.create_index("ix_jurisdictions_lgd_code", "jurisdictions", ["lgd_code"], unique=True)
    op.create_index("ix_jurisdictions_state_id", "jurisdictions", ["state_id"], unique=False)
    op.create_index("ix_jurisdictions_district_id", "jurisdictions", ["district_id"], unique=False)
    op.create_index("ix_jurisdictions_source_id", "jurisdictions", ["source_id"], unique=False)
    op.create_foreign_key("fk_jurisdictions_state_id", "jurisdictions", "states", ["state_id"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_jurisdictions_district_id", "jurisdictions", "districts", ["district_id"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_jurisdictions_source_id", "jurisdictions", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.drop_constraint("jurisdiction_authority_type_valid", "jurisdictions", type_="check")
    op.create_check_constraint(
        "jurisdiction_authority_type_valid",
        "jurisdictions",
        "authority_type IN ('municipal_corporation', 'municipal_council', 'municipality', "
        "'nagar_panchayat', 'gram_panchayat', 'municipal_committee', 'cantonment_board', "
        "'town_panchayat', 'ward', 'zone', 'other')",
    )

    # Extend jurisdiction_boundaries
    op.add_column("jurisdiction_boundaries", sa.Column("source_id", sa.Uuid(), nullable=True))
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("source_crs", sa.String(length=50), server_default="EPSG:4326", nullable=False),
    )
    op.add_column("jurisdiction_boundaries", sa.Column("source_url", sa.String(length=500), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("license_terms", sa.String(length=300), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("verification_status", sa.String(length=30), server_default="PENDING", nullable=False),
    )
    op.add_column("jurisdiction_boundaries", sa.Column("verification_notes", sa.String(length=500), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("verified_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("jurisdiction_boundaries", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("geometry_valid", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("has_overlap", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("overlap_details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index("ix_jurisdiction_boundaries_source_id", "jurisdiction_boundaries", ["source_id"], unique=False)
    op.create_index("ix_jurisdiction_boundaries_verification_status", "jurisdiction_boundaries", ["verification_status"], unique=False)
    op.create_foreign_key("fk_boundaries_source_id", "jurisdiction_boundaries", "data_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_boundaries_verified_by", "jurisdiction_boundaries", "users", ["verified_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_check_constraint(
        "boundary_verification_status_valid",
        "jurisdiction_boundaries",
        "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'OUTDATED', 'NEEDS_REVIEW')",
    )


def downgrade() -> None:
    """Revert Pan-India hierarchy and boundary verification extensions."""
    op.drop_constraint("boundary_verification_status_valid", "jurisdiction_boundaries", type_="check")
    op.drop_constraint("fk_boundaries_verified_by", "jurisdiction_boundaries", type_="foreignkey")
    op.drop_constraint("fk_boundaries_source_id", "jurisdiction_boundaries", type_="foreignkey")
    op.drop_index("ix_jurisdiction_boundaries_verification_status", table_name="jurisdiction_boundaries")
    op.drop_index("ix_jurisdiction_boundaries_source_id", table_name="jurisdiction_boundaries")
    for col in (
        "overlap_details",
        "has_overlap",
        "geometry_valid",
        "verified_at",
        "verified_by_user_id",
        "verification_notes",
        "verification_status",
        "acquired_at",
        "license_terms",
        "source_url",
        "source_crs",
        "source_id",
    ):
        op.drop_column("jurisdiction_boundaries", col)

    op.drop_constraint("jurisdiction_authority_type_valid", "jurisdictions", type_="check")
    op.create_check_constraint(
        "jurisdiction_authority_type_valid",
        "jurisdictions",
        "authority_type IN ('municipal_corporation', 'municipal_council', "
        "'municipal_committee', 'ward', 'zone', 'other')",
    )
    op.drop_constraint("fk_jurisdictions_source_id", "jurisdictions", type_="foreignkey")
    op.drop_constraint("fk_jurisdictions_district_id", "jurisdictions", type_="foreignkey")
    op.drop_constraint("fk_jurisdictions_state_id", "jurisdictions", type_="foreignkey")
    op.drop_index("ix_jurisdictions_source_id", table_name="jurisdictions")
    op.drop_index("ix_jurisdictions_district_id", table_name="jurisdictions")
    op.drop_index("ix_jurisdictions_state_id", table_name="jurisdictions")
    op.drop_index("ix_jurisdictions_lgd_code", table_name="jurisdictions")
    for col in ("source_id", "sub_district", "district_id", "state_id", "lgd_code"):
        op.drop_column("jurisdictions", col)

    op.drop_table("data_sources")
    op.drop_index("uq_districts_state_name_lower", table_name="districts")
    op.drop_table("districts")
    op.drop_table("states")
