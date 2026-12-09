"""Pan-India administrative hierarchy (States/UTs, Districts) and authoritative Data Source Registry."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class IndiaState(Base):
    """Indian State or Union Territory (28 States + 8 UTs)."""

    __tablename__ = "states"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="state_name_not_blank"),
        CheckConstraint("state_type IN ('state', 'union_territory')", name="state_type_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    state_type: Mapped[str] = mapped_column(String(30), default="state", server_default="state")
    lgd_code: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    iso_code: Mapped[str | None] = mapped_column(String(10), unique=True)
    source_name: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class IndiaDistrict(Base):
    """Administrative District (with optional Sub-District / Tehsil) under an Indian State/UT."""

    __tablename__ = "districts"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="district_name_not_blank"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    state_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("states.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), index=True)
    lgd_code: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    short_code: Mapped[str | None] = mapped_column(String(10))
    sub_district_or_tehsil: Mapped[str | None] = mapped_column(String(150))
    source_name: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    state: Mapped["IndiaState"] = relationship(foreign_keys=[state_id], lazy="selectin")


Index("uq_districts_state_name_lower", func.lower(IndiaDistrict.name), IndiaDistrict.state_id, unique=True)


class DataSource(Base):
    """Registry of official and third-party municipal boundary data sources."""

    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('official_government', 'state_gis', 'third_party')",
            name="data_source_type_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    source_type: Mapped[str] = mapped_column(String(40))
    url: Mapped[str] = mapped_column(String(500))
    license_terms: Mapped[str] = mapped_column(String(300))
    coverage_notes: Mapped[str | None] = mapped_column(String(500))
    requires_manual_verification: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class IndiaSubDistrict(Base):
    """Administrative Sub-District / Tehsil / Taluka / Block under an Indian District."""

    __tablename__ = "sub_districts"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="sub_district_name_not_blank"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    district_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("districts.id", ondelete="CASCADE"), index=True
    )
    state_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("states.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), index=True)
    lgd_code: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    census_2011_code: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class IndiaVillage(Base):
    """LGD Village mapped to Sub-District, District, State, and optional Gram Panchayat."""

    __tablename__ = "villages"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="village_name_not_blank"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    sub_district_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sub_districts.id", ondelete="SET NULL"), index=True
    )
    district_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("districts.id", ondelete="CASCADE"), index=True
    )
    state_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("states.id", ondelete="CASCADE"), index=True
    )
    gram_panchayat_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), index=True)
    lgd_code: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    census_2011_code: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
