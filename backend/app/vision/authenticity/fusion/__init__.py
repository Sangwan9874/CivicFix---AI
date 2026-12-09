"""CivicFix Evidence Fusion Engine package."""

from app.vision.authenticity.fusion.engine import fuse_evidence
from app.vision.authenticity.fusion.schemas import FusionDecision, FusionResult

__all__ = [
    "FusionDecision",
    "FusionResult",
    "fuse_evidence",
]

