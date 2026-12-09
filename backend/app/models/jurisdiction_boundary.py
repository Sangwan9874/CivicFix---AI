"""Versioned GeoJSON boundary geometry for municipal jurisdictions."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class JurisdictionBoundary(Base):
    """Versioned GeoJSON Polygon/MultiPolygon boundary with precomputed bounding box."""

    __tablename__ = "jurisdiction_boundaries"
    __table_args__ = (
        UniqueConstraint("jurisdiction_id", "version", name="uq_boundary_jurisdiction_version"),
        CheckConstraint("version >= 1", name="boundary_version_positive"),
        CheckConstraint(
            "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'OUTDATED', 'NEEDS_REVIEW', 'DEMO_ONLY', 'MANUALLY_DEFINED_PENDING_VERIFICATION')",
            name="boundary_verification_status_valid",
        ),
        CheckConstraint("min_lat BETWEEN -90 AND 90", name="boundary_min_lat_range"),
        CheckConstraint("max_lat BETWEEN -90 AND 90", name="boundary_max_lat_range"),
        CheckConstraint("min_lng BETWEEN -180 AND 180", name="boundary_min_lng_range"),
        CheckConstraint("max_lng BETWEEN -180 AND 180", name="boundary_max_lng_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    jurisdiction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jurisdictions.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    geojson: Mapped[dict] = mapped_column(JSONB)
    min_lat: Mapped[float] = mapped_column(Double, index=True)
    max_lat: Mapped[float] = mapped_column(Double, index=True)
    min_lng: Mapped[float] = mapped_column(Double, index=True)
    max_lng: Mapped[float] = mapped_column(Double, index=True)
    source: Mapped[str | None] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(
        String(40), default="OFFICIAL_OR_UPLOADED", server_default="OFFICIAL_OR_UPLOADED"
    )
    is_official: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="SET NULL"), index=True
    )
    source_crs: Mapped[str] = mapped_column(String(50), default="EPSG:4326", server_default="EPSG:4326")
    source_url: Mapped[str | None] = mapped_column(String(500))
    license_terms: Mapped[str | None] = mapped_column(String(300))
    acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geometry_type: Mapped[str | None] = mapped_column(String(30))
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validation_report: Mapped[dict | None] = mapped_column(JSONB)
    simplified_geojson: Mapped[dict | None] = mapped_column(JSONB)
    verification_status: Mapped[str] = mapped_column(
        String(50), default="PENDING", server_default="PENDING", index=True
    )
    verification_notes: Mapped[str | None] = mapped_column(String(500))
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geometry_valid: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    has_overlap: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    overlap_details: Mapped[dict | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", index=True)
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def area_sq_km(self) -> float | None:
        if isinstance(self.validation_report, dict):
            val = self.validation_report.get("area_sq_km")
            return float(val) if val is not None else None
        return None

    @property
    def perimeter_km(self) -> float | None:
        if isinstance(self.validation_report, dict):
            val = self.validation_report.get("perimeter_km")
            return float(val) if val is not None else None
        return None
