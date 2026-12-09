"""Add institutions, campus categories, and demo boundary safety flags.

Revision ID: h4c5d6e7f8a9
Revises: g3b4c5d6e7f8
Create Date: 2026-12-07 20:10:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "h4c5d6e7f8a9"
down_revision = "g3b4c5d6e7f8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("jurisdiction_authority_type_valid", "jurisdictions", type_="check")
    op.create_check_constraint(
        "jurisdiction_authority_type_valid",
        "jurisdictions",
        "authority_type IN ('municipal_corporation', 'municipal_council', 'municipality', "
        "'nagar_panchayat', 'gram_panchayat', 'block_panchayat', 'district_panchayat', "
        "'traditional_local_body', 'municipal_committee', 'cantonment_board', "
        "'town_panchayat', 'development_authority', 'district_authority', "
        "'state_authority', 'institution', 'ward', 'zone', 'other')",
    )

    op.drop_constraint("boundary_verification_status_valid", "jurisdiction_boundaries", type_="check")
    op.create_check_constraint(
        "boundary_verification_status_valid",
        "jurisdiction_boundaries",
        "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'OUTDATED', 'NEEDS_REVIEW', 'DEMO_ONLY')",
    )
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("source_type", sa.String(40), nullable=False, server_default="OFFICIAL_OR_UPLOADED"),
    )
    op.add_column(
        "jurisdiction_boundaries",
        sa.Column("is_official", sa.Boolean(), nullable=False, server_default="true"),
    )

    op.create_table(
        "institutions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(60), nullable=False, unique=True),
        sa.Column("institution_type", sa.String(50), nullable=False, server_default="university"),
        sa.Column("jurisdiction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jurisdictions.id", ondelete="SET NULL"), nullable=True, unique=True),
        sa.Column("campus_boundary_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("jurisdiction_boundaries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("btrim(name) <> ''", name="institution_name_not_blank"),
        sa.CheckConstraint("btrim(code) <> ''", name="institution_code_not_blank"),
        sa.CheckConstraint("status IN ('active', 'inactive')", name="institution_status_valid"),
    )
    op.create_index("ix_institutions_code", "institutions", ["code"])
    op.create_index("ix_institutions_status", "institutions", ["status"])

    op.add_column(
        "official_profiles",
        sa.Column("institution_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_official_profiles_institution_id", "official_profiles", ["institution_id"])

    op.add_column(
        "reports",
        sa.Column("institution_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("reports", sa.Column("authority_type", sa.String(30), nullable=True))
    op.add_column("reports", sa.Column("reported_institution_code", sa.String(60), nullable=True))
    op.add_column("reports", sa.Column("student_affiliation", sa.String(120), nullable=True))
    op.create_index("ix_reports_institution_id", "reports", ["institution_id"])

    # Update report category check constraint if present
    op.execute("ALTER TABLE reports DROP CONSTRAINT IF EXISTS ck_reports_category_valid")
    op.execute("ALTER TABLE reports DROP CONSTRAINT IF EXISTS category_valid")
    op.create_check_constraint(
        "category_valid",
        "reports",
        "category IN ('road_damage', 'garbage', 'streetlight', 'other', "
        "'classroom_infrastructure', 'hostel_facilities', 'drinking_water', "
        "'washroom_sanitation', 'campus_lighting', 'campus_roads', "
        "'waste_management', 'other_campus_issues')",
    )


def downgrade() -> None:
    op.execute("ALTER TABLE reports DROP CONSTRAINT IF EXISTS ck_reports_category_valid")
    op.execute("ALTER TABLE reports DROP CONSTRAINT IF EXISTS category_valid")
    op.create_check_constraint(
        "category_valid",
        "reports",
        "category IN ('road_damage', 'garbage', 'streetlight', 'other')",
    )
    op.drop_index("ix_reports_institution_id", table_name="reports")
    op.drop_column("reports", "student_affiliation")
    op.drop_column("reports", "reported_institution_code")
    op.drop_column("reports", "authority_type")
    op.drop_column("reports", "institution_id")
    op.drop_index("ix_official_profiles_institution_id", table_name="official_profiles")
    op.drop_column("official_profiles", "institution_id")
    op.drop_table("institutions")
    op.drop_column("jurisdiction_boundaries", "is_official")
    op.drop_column("jurisdiction_boundaries", "source_type")
    op.drop_constraint("boundary_verification_status_valid", "jurisdiction_boundaries", type_="check")
    op.create_check_constraint(
        "boundary_verification_status_valid",
        "jurisdiction_boundaries",
        "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'OUTDATED', 'NEEDS_REVIEW')",
    )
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
