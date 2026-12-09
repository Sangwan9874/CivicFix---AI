"""AI image authenticity verification package."""

from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    get_classifier,
    set_classifier,
)
from app.vision.authenticity.dda_model import (
    DINOv2ModelWithLoRA,
    build_dda_model,
    load_verified_dda_checkpoint,
)
from app.vision.authenticity.evaluation import (
    evaluate_crop_strategies,
)
from app.vision.authenticity.persistence import (
    get_latest_verification_for_evidence,
    get_verification_by_id,
    get_verifications_by_hash,
    get_verifications_for_report,
    record_verification,
)
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityScores,
    AuthenticityStatus,
    DDAVerifyOut,
    FusionVerifyOut,
    PersistenceVerifyOut,
    ProvenanceVerifyOut,
    UnifiedAuthenticityVerifyResponse,
)
from app.vision.authenticity.service import (
    check_image_authenticity,
    convert_heic_upload_for_preview,
    validate_original_image_bytes,
    verify_image_authenticity,
)

__all__ = [
    "AIGeneratedImageClassifier",
    "DINOv2ModelWithLoRA",
    "get_classifier",
    "set_classifier",
    "build_dda_model",
    "load_verified_dda_checkpoint",
    "evaluate_crop_strategies",
    "AuthenticityCheckResponse",
    "AuthenticityClassification",
    "AuthenticityScores",
    "AuthenticityStatus",
    "DDAVerifyOut",
    "FusionVerifyOut",
    "PersistenceVerifyOut",
    "ProvenanceVerifyOut",
    "UnifiedAuthenticityVerifyResponse",
    "check_image_authenticity",
    "convert_heic_upload_for_preview",
    "validate_original_image_bytes",
    "verify_image_authenticity",
    "record_verification",
    "get_verifications_for_report",
    "get_verifications_by_hash",
    "get_verification_by_id",
    "get_latest_verification_for_evidence",
]

