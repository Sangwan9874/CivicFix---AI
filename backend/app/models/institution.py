"""SQLAlchemy ORM model for Campus / University / Institutional authorities."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Institution(Base):
    """Independent institutional authority (e.g., University campus) with its own boundary."""

    __tablename__ = "institutions"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="institution_name_not_blank"),
        CheckConstraint("btrim(code) <> ''", name="institution_code_not_blank"),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="institution_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    institution_type: Mapped[str] = mapped_column(String(50), default="university", server_default="university")
    jurisdiction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="SET NULL"), unique=True, index=True
    )
    campus_boundary_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdiction_boundaries.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
