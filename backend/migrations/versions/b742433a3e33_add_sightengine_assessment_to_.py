"""add_sightengine_assessment_to_authenticity_verifications

Revision ID: b742433a3e33
Revises: 9db32ae1ff2b
Create Date: 2026-11-23 23:44:26.104917

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b742433a3e33'
down_revision: Union[str, Sequence[str], None] = '9db32ae1ff2b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema to add Sightengine columns."""
    op.add_column('image_authenticity_verifications', sa.Column('sightengine_status', sa.String(length=30), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('sightengine_ai_score', sa.Float(), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('sightengine_model', sa.String(length=100), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('sightengine_explanation', sa.Text(), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('sightengine_error_code', sa.String(length=50), nullable=True))


def downgrade() -> None:
    """Downgrade schema to remove Sightengine columns."""
    op.drop_column('image_authenticity_verifications', 'sightengine_error_code')
    op.drop_column('image_authenticity_verifications', 'sightengine_explanation')
    op.drop_column('image_authenticity_verifications', 'sightengine_model')
    op.drop_column('image_authenticity_verifications', 'sightengine_ai_score')
    op.drop_column('image_authenticity_verifications', 'sightengine_status')
