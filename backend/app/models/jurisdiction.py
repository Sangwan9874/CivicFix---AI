"""SQLAlchemy ORM model for hierarchical municipal jurisdictions."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

AUTHORITY_TYPES = (
    "municipal_corporation",
    "municipal_council",
    "municipality",
    "nagar_panchayat",
    "gram_panchayat",
    "block_panchayat",
    "district_panchayat",
    "traditional_local_body",
    "municipal_committee",
    "cantonment_board",
    "town_panchayat",
    "development_authority",
    "district_authority",
    "state_authority",
    "institution",
    "ward",
    "zone",
    "other",
)


class Jurisdiction(Base):
    """Administrative municipal authority or sub-jurisdiction (ward/zone)."""

    __tablename__ = "jurisdictions"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="jurisdiction_name_not_blank"),
        CheckConstraint("btrim(code) <> ''", name="jurisdiction_code_not_blank"),
        CheckConstraint(
            "authority_type IN ('municipal_corporation', 'municipal_council', 'municipality', "
            "'nagar_panchayat', 'gram_panchayat', 'block_panchayat', 'district_panchayat', "
            "'traditional_local_body', 'municipal_committee', 'cantonment_board', "
            "'town_panchayat', 'development_authority', 'district_authority', "
            "'state_authority', 'institution', 'ward', 'zone', 'other')",
            name="jurisdiction_authority_type_valid",
        ),
        CheckConstraint("hierarchy_level >= 1", name="jurisdiction_hierarchy_level_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    lgd_code: Mapped[str | None] = mapped_column(String(30), unique=True, index=True)
    authority_type: Mapped[str] = mapped_column(String(50), index=True)
    state_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("states.id", ondelete="RESTRICT"), index=True
    )
    district_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("districts.id", ondelete="RESTRICT"), index=True
    )
    state: Mapped[str] = mapped_column(String(100), index=True)
    district: Mapped[str] = mapped_column(String(100))
    sub_district: Mapped[str | None] = mapped_column(String(150))
    city: Mapped[str] = mapped_column(String(100), index=True)
    ward_or_zone: Mapped[str | None] = mapped_column(String(100))
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="SET NULL"), index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="RESTRICT"), index=True
    )
    hierarchy_level: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    priority: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    color_hex: Mapped[str] = mapped_column(String(20), default="#059669", server_default="#059669")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    parent: Mapped["Jurisdiction | None"] = relationship(
        remote_side="Jurisdiction.id", foreign_keys=[parent_id]
    )


class JurisdictionDistrict(Base):
    """Many-to-many link for authorities spanning multiple districts (e.g. Greater Mumbai, Hyderabad)."""

    __tablename__ = "jurisdiction_districts"
    __table_args__ = (
        UniqueConstraint("jurisdiction_id", "district_id", name="uq_jurisdiction_district"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="CASCADE"), index=True
    )
    district_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("districts.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
