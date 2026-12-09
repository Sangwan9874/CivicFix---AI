"""create_image_authenticity_verifications_table

Revision ID: 96ad2d26f1ff
Revises: 8a33175aebb8
Create Date: 2026-11-18 17:46:26.880943

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '96ad2d26f1ff'
down_revision: Union[str, Sequence[str], None] = '8a33175aebb8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'image_authenticity_verifications',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('report_id', sa.Uuid(), nullable=True),
        sa.Column('evidence_id', sa.Uuid(), nullable=True),
        sa.Column('image_sha256', sa.String(length=64), nullable=False),
        sa.Column('provenance_provider', sa.String(length=50), server_default='openai', nullable=False),
        sa.Column('provenance_status', sa.String(length=30), nullable=False),
        sa.Column('provenance_issuer', sa.String(length=255), nullable=True),
        sa.Column('provenance_model', sa.String(length=100), nullable=True),
        sa.Column('provenance_generated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('provenance_signals', sa.JSON(), nullable=True),
        sa.Column('provenance_error_code', sa.String(length=50), nullable=True),
        sa.Column('dda_status', sa.String(length=50), nullable=False),
        sa.Column('dda_ai_score', sa.Float(), nullable=True),
        sa.Column('dda_real_score', sa.Float(), nullable=True),
        sa.Column('dda_confidence', sa.Float(), nullable=True),
        sa.Column('dda_calibrated', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('fusion_decision', sa.String(length=60), nullable=False),
        sa.Column('fusion_reason', sa.Text(), nullable=False),
        sa.Column('evidence_agreement', sa.Boolean(), nullable=True),
        sa.Column('manual_review_required', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('verification_timestamp', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('verification_version', sa.String(length=50), server_default='v1.0', nullable=False),
        sa.CheckConstraint('length(image_sha256) = 64', name=op.f('ck_image_authenticity_verifications_sha256_length_64')),
        sa.CheckConstraint('dda_ai_score IS NULL OR (dda_ai_score >= 0.0 AND dda_ai_score <= 1.0)', name=op.f('ck_image_authenticity_verifications_dda_ai_score_range')),
        sa.CheckConstraint('dda_real_score IS NULL OR (dda_real_score >= 0.0 AND dda_real_score <= 1.0)', name=op.f('ck_image_authenticity_verifications_dda_real_score_range')),
        sa.CheckConstraint('dda_confidence IS NULL OR (dda_confidence >= 0.0 AND dda_confidence <= 1.0)', name=op.f('ck_image_authenticity_verifications_dda_confidence_range')),
        sa.ForeignKeyConstraint(['evidence_id'], ['evidence.id'], name=op.f('fk_image_authenticity_verifications_evidence_id_evidence'), ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_image_authenticity_verifications_report_id_reports'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_image_authenticity_verifications'))
    )
    op.create_index(op.f('ix_image_authenticity_verifications_evidence_id'), 'image_authenticity_verifications', ['evidence_id'], unique=False)
    op.create_index(op.f('ix_image_authenticity_verifications_image_sha256'), 'image_authenticity_verifications', ['image_sha256'], unique=False)
    op.create_index(op.f('ix_image_authenticity_verifications_report_id'), 'image_authenticity_verifications', ['report_id'], unique=False)
    op.create_index(op.f('ix_image_authenticity_verifications_verification_timestamp'), 'image_authenticity_verifications', ['verification_timestamp'], unique=False)
    op.create_index('ix_auth_verif_image_hash_ts', 'image_authenticity_verifications', ['image_sha256', 'verification_timestamp'], unique=False)
    op.create_index('ix_auth_verif_report_id_ts', 'image_authenticity_verifications', ['report_id', 'verification_timestamp'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_auth_verif_report_id_ts', table_name='image_authenticity_verifications')
    op.drop_index('ix_auth_verif_image_hash_ts', table_name='image_authenticity_verifications')
    op.drop_index(op.f('ix_image_authenticity_verifications_verification_timestamp'), table_name='image_authenticity_verifications')
    op.drop_index(op.f('ix_image_authenticity_verifications_report_id'), table_name='image_authenticity_verifications')
    op.drop_index(op.f('ix_image_authenticity_verifications_image_sha256'), table_name='image_authenticity_verifications')
    op.drop_index(op.f('ix_image_authenticity_verifications_evidence_id'), table_name='image_authenticity_verifications')
    op.drop_table('image_authenticity_verifications')
