"""Department responsibility mapping rules for Pan-India grievance routing."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.choices import ISSUE_CATEGORIES, sql_list


class DepartmentResponsibilityRule(Base):
    """Maps (jurisdiction/state/authority_type, issue_category, asset_type) to a department."""

    __tablename__ = "department_responsibility_rules"
    __table_args__ = (
        CheckConstraint(
            f"issue_category IN ({sql_list(ISSUE_CATEGORIES)})",
            name="dept_rule_issue_category_valid",
        ),
        CheckConstraint("btrim(department_name) <> ''", name="dept_rule_department_not_blank"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="CASCADE"), index=True
    )
    state_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("states.id", ondelete="CASCADE"), index=True
    )
    authority_type: Mapped[str | None] = mapped_column(String(50), index=True)
    issue_category: Mapped[str] = mapped_column(String(40), index=True)
    asset_type: Mapped[str | None] = mapped_column(String(60))
    department_name: Mapped[str] = mapped_column(String(150))
    priority: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
