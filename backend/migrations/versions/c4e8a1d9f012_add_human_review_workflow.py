"""add_human_review_workflow

Revision ID: c4e8a1d9f012
Revises: b742433a3e33
Create Date: 2026-11-25 19:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4e8a1d9f012"
down_revision: Union[str, Sequence[str], None] = "b742433a3e33"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add human review columns to reports and create human_review_audits table."""
    op.add_column(
        "reports",
        sa.Column(
            "authenticity_status",
            sa.String(length=40),
            server_default="INCONCLUSIVE",
            nullable=False,
        ),
    )
    op.add_column(
        "reports",
        sa.Column(
            "human_review_status",
            sa.String(length=30),
            server_default="NOT_REQUIRED",
            nullable=False,
        ),
    )
    op.add_column("reports", sa.Column("human_review_reason", sa.String(length=255), nullable=True))
    op.add_column("reports", sa.Column("human_reviewer_id", sa.Uuid(), nullable=True))
    op.add_column(
        "reports", sa.Column("human_reviewed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("reports", sa.Column("human_review_notes", sa.Text(), nullable=True))
    op.add_column("reports", sa.Column("human_rejection_reason", sa.Text(), nullable=True))

    op.create_index("ix_reports_authenticity_status", "reports", ["authenticity_status"])
    op.create_index("ix_reports_human_review_status", "reports", ["human_review_status"])
    op.create_index("ix_reports_human_reviewer_id", "reports", ["human_reviewer_id"])
    op.create_foreign_key(
        "fk_reports_human_reviewer_id_users",
        "reports",
        "users",
        ["human_reviewer_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "authenticity_status_valid",
        "reports",
        "authenticity_status IN ('VERIFIED', 'AI_DETECTED', 'INCONCLUSIVE', "
        "'VERIFICATION_UNAVAILABLE', 'PENDING_HUMAN_REVIEW', 'HUMAN_VERIFIED', 'HUMAN_REJECTED')",
    )
    op.create_check_constraint(
        "human_review_status_valid",
        "reports",
        "human_review_status IN ('NOT_REQUIRED', 'PENDING', 'APPROVED', 'REJECTED')",
    )

    op.create_table(
        "human_review_audits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("previous_authenticity_status", sa.String(length=40), nullable=True),
        sa.Column("new_authenticity_status", sa.String(length=40), nullable=True),
        sa.Column("previous_review_status", sa.String(length=30), nullable=True),
        sa.Column("new_review_status", sa.String(length=30), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('REQUESTED', 'APPROVED', 'REJECTED', 'NOTE_ADDED')",
            name="human_review_audit_action_valid",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["report_id"], ["reports.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_human_review_audits_report_id", "human_review_audits", ["report_id"])
    op.create_index(
        "ix_human_review_audits_actor_user_id", "human_review_audits", ["actor_user_id"]
    )
    op.create_index("ix_human_review_audits_created_at", "human_review_audits", ["created_at"])
    op.create_index(
        "ix_human_review_audits_report_id_created_at",
        "human_review_audits",
        ["report_id", "created_at"],
    )


def downgrade() -> None:
    """Remove human_review_audits table and human review columns from reports."""
    op.drop_index("ix_human_review_audits_report_id_created_at", table_name="human_review_audits")
    op.drop_index("ix_human_review_audits_created_at", table_name="human_review_audits")
    op.drop_index("ix_human_review_audits_actor_user_id", table_name="human_review_audits")
    op.drop_index("ix_human_review_audits_report_id", table_name="human_review_audits")
    op.drop_table("human_review_audits")

    op.drop_constraint("human_review_status_valid", "reports", type_="check")
    op.drop_constraint("authenticity_status_valid", "reports", type_="check")
    op.drop_constraint("fk_reports_human_reviewer_id_users", "reports", type_="foreignkey")
    op.drop_index("ix_reports_human_reviewer_id", table_name="reports")
    op.drop_index("ix_reports_human_review_status", table_name="reports")
    op.drop_index("ix_reports_authenticity_status", table_name="reports")

    op.drop_column("reports", "human_rejection_reason")
    op.drop_column("reports", "human_review_notes")
    op.drop_column("reports", "human_reviewed_at")
    op.drop_column("reports", "human_reviewer_id")
    op.drop_column("reports", "human_review_reason")
    op.drop_column("reports", "human_review_status")
    op.drop_column("reports", "authenticity_status")
