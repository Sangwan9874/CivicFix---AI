"""SQLAlchemy ORM model for append-only image authenticity verification records.

Stores cryptographic SHA-256 hashes alongside results from Layer 1 (OpenAI
Content Provenance), Layer 2 (CivicFix DDA visual classifier), legacy/auxiliary
Layer 3 signals (Gemini/Sightengine), and the final fusion decision.
"""

# --- Section: Imports ---
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


# --- Section: ImageAuthenticityVerification Model ---
class ImageAuthenticityVerification(Base):
    """Persistent audit log of image authenticity assessments.

    Combines Layer 1 (OpenAI Content Provenance) with Layer 2 (CivicFix DDA
    Visual Authenticity) and the fused decision outcome.

    Audit Principle:
    This table is append-only. Each verification attempt is recorded as a new
    row to preserve full provenance history over time across re-submissions,
    model upgrades, and municipal reviews.
    """

    __tablename__ = "image_authenticity_verifications"
    __table_args__ = (
        CheckConstraint("length(image_sha256) = 64", name="sha256_length_64"),
        CheckConstraint(
            "dda_ai_score IS NULL OR (dda_ai_score >= 0.0 AND dda_ai_score <= 1.0)",
            name="dda_ai_score_range",
        ),
        CheckConstraint(
            "dda_real_score IS NULL OR (dda_real_score >= 0.0 AND dda_real_score <= 1.0)",
            name="dda_real_score_range",
        ),
        CheckConstraint(
            "dda_confidence IS NULL OR (dda_confidence >= 0.0 AND dda_confidence <= 1.0)",
            name="dda_confidence_range",
        ),
        Index(
            "ix_auth_verif_report_id_ts",
            "report_id",
            "verification_timestamp",
        ),
        Index(
            "ix_auth_verif_image_hash_ts",
            "image_sha256",
            "verification_timestamp",
        ),
    )

    # Primary key UUID generated on insert.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    # Optional FK to the associated Report (SET NULL on delete for decoupled pre-upload checks).
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Optional FK to the uploaded Evidence record (SET NULL on delete).
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Lowercase 64-character hex SHA-256 digest of the verified image bytes (indexed).
    image_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    # Layer 1 provenance provider identifier (defaults to 'openai').
    provenance_provider: Mapped[str] = mapped_column(
        String(50),
        default="openai",
        server_default="openai",
        nullable=False,
    )
    # Layer 1 provenance check outcome status (non-null).
    provenance_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )
    # Detected content provenance issuer/generator name, if present.
    provenance_issuer: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    # Detected generative model identifier from provenance metadata, if present.
    provenance_model: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    # Timestamp when the image was generated according to provenance metadata.
    provenance_generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    # Raw structured provenance signal list returned by Layer 1.
    provenance_signals: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    # Error code if Layer 1 provenance check failed or timed out.
    provenance_error_code: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    # Layer 2 DDA visual authenticity status (non-null).
    dda_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    # DDA AI-generated probability score in [0.0, 1.0].
    dda_ai_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    # DDA real-photograph probability score in [0.0, 1.0].
    dda_real_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    # DDA prediction confidence score in [0.0, 1.0].
    dda_confidence: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    # Whether calibrated classification thresholds were applied during DDA inference.
    dda_calibrated: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )

    # Historical Layer 3 Gemini visual assessment status.
    gemini_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )
    # Gemini model identifier used for visual assessment.
    gemini_model: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    # Textual explanation from Gemini visual assessment.
    gemini_explanation: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    # Error code if Gemini visual assessment failed.
    gemini_error_code: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    # Layer 3 Sightengine AI image detection status.
    sightengine_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )
    # Sightengine AI-generated probability score.
    sightengine_ai_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    # Sightengine model identifier.
    sightengine_model: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    # Human-readable summary from Sightengine check.
    sightengine_explanation: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    # Error code if Sightengine request failed.
    sightengine_error_code: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    # Final fused authenticity decision (non-null).
    fusion_decision: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )
    # Human-readable explanation of how the fusion decision was reached.
    fusion_reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    # Whether multi-layer signals agreed (NULL if only one layer produced a verdict).
    evidence_agreement: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )
    # Whether this verification requires escalation to human review.
    manual_review_required: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )

    # UTC timestamp when this verification record was created (indexed).
    verification_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    # Schema/pipeline version tag for this verification record (defaults to 'v1.0').
    verification_version: Mapped[str] = mapped_column(
        String(50),
        default="v1.0",
        server_default="v1.0",
        nullable=False,
    )

