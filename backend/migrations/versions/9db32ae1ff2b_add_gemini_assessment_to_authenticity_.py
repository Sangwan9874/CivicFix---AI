"""add_gemini_assessment_to_authenticity_verifications

Revision ID: 9db32ae1ff2b
Revises: 96ad2d26f1ff
Create Date: 2026-11-23 22:17:23.705927

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9db32ae1ff2b'
down_revision: Union[str, Sequence[str], None] = '96ad2d26f1ff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('image_authenticity_verifications', sa.Column('gemini_status', sa.String(length=30), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('gemini_model', sa.String(length=100), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('gemini_explanation', sa.Text(), nullable=True))
    op.add_column('image_authenticity_verifications', sa.Column('gemini_error_code', sa.String(length=50), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('image_authenticity_verifications', 'gemini_error_code')
    op.drop_column('image_authenticity_verifications', 'gemini_explanation')
    op.drop_column('image_authenticity_verifications', 'gemini_model')
    op.drop_column('image_authenticity_verifications', 'gemini_status')
