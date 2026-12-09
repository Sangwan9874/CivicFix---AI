"""Verified Dual Data Alignment (DDA) image authenticity classifier service.

Loads Meta DINOv2 ViT-L/14 (no registers) with custom DDA LoRA adapters and
`base_model.fc` linear binary head from the verified `DDA_ckpt.pth` checkpoint.
Runs deterministic single-center-crop (336x336 + CLIP normalization) inference
on CUDA, Apple Silicon MPS, or CPU with thread-safe singleton lifecycle.
"""

from __future__ import annotations

import logging
import math
import threading
from pathlib import Path
from typing import Any, Optional, Tuple

from app.config import (
    DEFAULT_OPERATIONAL_AI_THRESHOLD,
    DEFAULT_OPERATIONAL_REAL_THRESHOLD,
    vision_allow_hf_cache_lookup,
    vision_checkpoint_path,
    vision_device,
    vision_model_type,
    vision_operational_thresholds,
    vision_thresholds,
)
from app.errors import ApiError
from app.vision.authenticity.dda_model import (
    DDA_CKPT_FILENAME,
    DDA_HF_REPO_ID,
    DDA_HF_REVISION,
    DDA_MODEL_IDENTIFIER,
    DDA_MODEL_VERSION,
    load_verified_dda_checkpoint,
)
from app.vision.authenticity.preprocessing import preprocess_bytes_for_dda
from app.vision.authenticity.schemas import (
    AuthenticityCheckResponse,
    AuthenticityClassification,
    AuthenticityScores,
    AuthenticityStatus,
)

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME = DDA_MODEL_IDENTIFIER
DEFAULT_MODEL_VERSION = DDA_MODEL_VERSION
DEFAULT_CHECKPOINT_PATH = (
    Path.home() / ".cache" / "civicfix" / "models" / "dda" / DDA_CKPT_FILENAME
)


def _select_device(requested_device: Optional[str] = None) -> str:
    """Resolve runtime device with priority CUDA -> Apple Silicon MPS -> CPU."""
    import torch

    target = (requested_device or vision_device()).strip().lower()
    if target not in {"auto", "cuda", "mps", "cpu"}:
        raise ValueError(f"Unsupported inference device: {target!r}")

    if target == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("Requested CUDA inference device is unavailable.")
        return "cuda"

    if target == "mps":
        if not (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()):
            raise RuntimeError("Requested Apple Silicon MPS inference device is unavailable.")
        return "mps"

    if target == "cpu":
        return "cpu"

    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def resolve_checkpoint_path(explicit_path: Optional[str | Path] = None) -> Optional[Path]:
    """Locate a locally installed DDA checkpoint without downloading from network.

    Precedence:
    1. Explicit path argument or `VISION_DDA_CHECKPOINT_PATH` environment variable.
    2. Default local cache `~/.cache/civicfix/models/dda/DDA_ckpt.pth`.
    3. Local Hugging Face Hub cache (`local_files_only=True`) if allowed.
    """
    configured = str(explicit_path).strip() if explicit_path is not None else ""
    if not configured:
        configured = vision_checkpoint_path() or ""

    if configured:
        return Path(configured).expanduser().resolve()

    if DEFAULT_CHECKPOINT_PATH.is_file():
        return DEFAULT_CHECKPOINT_PATH.resolve()

    if vision_allow_hf_cache_lookup():
        try:
            from huggingface_hub import hf_hub_download

            cached = hf_hub_download(
                repo_id=DDA_HF_REPO_ID,
                filename=DDA_CKPT_FILENAME,
                revision=DDA_HF_REVISION,
                local_files_only=True,
            )
            cached_path = Path(cached).resolve()
            if cached_path.is_file():
                return cached_path
        except Exception:
            return None

    return None


def _sanitize_load_error(exc: Exception) -> str:
    """Convert internal load errors into safe messages without leaking host paths."""
    if isinstance(exc, FileNotFoundError):
        return (
            "Verified DDA checkpoint is missing or unavailable. "
            "Run backend/scripts/download_dda_model.py to install it locally."
        )
    message = str(exc)
    if any(
        term in message
        for term in ("SHA-256", "size mismatch", "tensor count", "parameter count", "Classifier head", "Invalid DDA")
    ):
        return "Verified DDA checkpoint failed integrity or architecture verification."
    if "VISION_MODEL" in message or "Unsupported inference device" in message or "unavailable" in message.lower():
        return "Configured DDA runtime device or engine setting is unavailable."
    return f"Authenticity detection model unavailable ({type(exc).__name__})."


def classify_probabilities(
    ai_prob: float,
    real_prob: float,
    *,
    ai_threshold: Optional[float],
    real_threshold: Optional[float],
    device: Optional[str],
    operational_ai_threshold: Optional[float] = None,
    operational_real_threshold: Optional[float] = None,
) -> Tuple[AuthenticityStatus, AuthenticityClassification, str, float, bool, str]:
    """Map DDA probabilities into status + normalized classification labels.

    Empirical calibration status (`calibrated=True`) is strictly separated from
    operational threshold classification (`calibrated=False`, default 0.70).
    """
    is_calibrated = ai_threshold is not None and real_threshold is not None
    eff_ai = (
        ai_threshold
        if is_calibrated
        else (
            operational_ai_threshold
            if operational_ai_threshold is not None
            else DEFAULT_OPERATIONAL_AI_THRESHOLD
        )
    )
    eff_real = (
        real_threshold
        if is_calibrated
        else (
            operational_real_threshold
            if operational_real_threshold is not None
            else DEFAULT_OPERATIONAL_REAL_THRESHOLD
        )
    )

    if ai_prob >= eff_ai and ai_prob > real_prob:
        if is_calibrated:
            details = (
                f"Elevated synthetic/AI-generation signal detected by DDA "
                f"({ai_prob * 100:.1f}% AI, threshold {eff_ai * 100:.1f}%)."
            )
        else:
            details = (
                f"Operational DDA classification on {device or 'unknown'}: AI_GENERATED "
                f"({ai_prob * 100:.1f}% AI, {real_prob * 100:.1f}% Real; operational threshold {eff_ai * 100:.0f}%). "
                f"Empirical CivicFix thresholds are not yet calibrated; human review recommended."
            )
        return (
            AuthenticityStatus.AI_GENERATION_SUSPECTED,
            AuthenticityClassification.LIKELY_AI_GENERATED,
            "AI_GENERATED",
            ai_prob,
            is_calibrated,
            details,
        )

    if real_prob >= eff_real and real_prob > ai_prob:
        if is_calibrated:
            details = (
                f"No significant AI-generation artifacts detected by DDA "
                f"({real_prob * 100:.1f}% Real, threshold {eff_real * 100:.1f}%)."
            )
        else:
            details = (
                f"Operational DDA classification on {device or 'unknown'}: REAL "
                f"({real_prob * 100:.1f}% Real, {ai_prob * 100:.1f}% AI; operational threshold {eff_real * 100:.0f}%). "
                f"Empirical CivicFix thresholds are not yet calibrated; advisory only."
            )
        return (
            AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
            AuthenticityClassification.LIKELY_REAL,
            "REAL",
            real_prob,
            is_calibrated,
            details,
        )

    confidence = round(max(ai_prob, real_prob), 4)
    if is_calibrated:
        details = (
            f"Inconclusive DDA signal (AI={ai_prob:.4f}, Real={real_prob:.4f}): "
            f"neither score meets calibrated thresholds "
            f"(AI>={eff_ai:.2f}, Real>={eff_real:.2f})."
        )
    else:
        details = (
            f"Operational DDA classification on {device or 'unknown'}: INCONCLUSIVE "
            f"(AI={ai_prob * 100:.1f}%, Real={real_prob * 100:.1f}%; neither score reached "
            f"the {eff_ai * 100:.0f}%/{eff_real * 100:.0f}% operational thresholds). "
            f"Empirical CivicFix thresholds are not yet calibrated."
        )
    return (
        AuthenticityStatus.INCONCLUSIVE,
        AuthenticityClassification.INCONCLUSIVE,
        "INCONCLUSIVE",
        confidence,
        is_calibrated,
        details,
    )


class AIGeneratedImageClassifier:
    """Thread-safe singleton classifier running the verified DDA model."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL_NAME,
        lazy_load: bool = True,
        *,
        checkpoint_path: Optional[str | Path] = None,
        device: Optional[str] = None,
        ai_threshold: Optional[float] = None,
        real_threshold: Optional[float] = None,
    ) -> None:
        self.model_name = model_name
        self.model_version = DEFAULT_MODEL_VERSION
        self._explicit_checkpoint_path = checkpoint_path
        self._requested_device = device
        self._explicit_ai_threshold = ai_threshold
        self._explicit_real_threshold = real_threshold

        self._model: Any = None
        self._device: Optional[str] = None
        self._checkpoint_metadata: dict[str, Any] = {}
        self._is_loaded: bool = False
        self._load_error: Optional[str] = None
        self._init_lock = threading.Lock()
        self._infer_lock = threading.Lock()

        if not lazy_load:
            self.load()

    def load(self) -> bool:
        """Load and strictly verify the DDA checkpoint once in a thread-safe manner.

        Never triggers network downloads and never falls back to `strict=False`
        or legacy detectors.
        """
        if self._is_loaded and self._model is not None:
            return True

        with self._init_lock:
            if self._is_loaded and self._model is not None:
                return True

            try:
                vision_model_type()
                device_str = _select_device(self._requested_device)
                ckpt_path = resolve_checkpoint_path(self._explicit_checkpoint_path)
                if ckpt_path is None or not ckpt_path.is_file():
                    raise FileNotFoundError("DDA checkpoint not found locally.")

                logger.info(
                    "Loading verified DDA model (%s) on device=%s",
                    self.model_version,
                    device_str,
                )
                model, metadata = load_verified_dda_checkpoint(ckpt_path, device=device_str)

                self._model = model
                self._device = device_str
                self._checkpoint_metadata = metadata
                self._is_loaded = True
                self._load_error = None
                logger.info(
                    "Loaded DDA model %s on %s (tensors=%s, params=%s)",
                    self.model_version,
                    self._device,
                    metadata.get("tensor_count"),
                    metadata.get("param_count"),
                )
                return True
            except Exception as exc:
                self._model = None
                self._device = None
                self._checkpoint_metadata = {}
                self._is_loaded = False
                self._load_error = _sanitize_load_error(exc)
                logger.warning("Could not load verified DDA model (%s): %s", type(exc).__name__, exc)
                return False

    @property
    def is_available(self) -> bool:
        return self._is_loaded and self._model is not None

    @property
    def device(self) -> Optional[str]:
        return self._device

    def _resolve_thresholds(self) -> Tuple[Optional[float], Optional[float]]:
        if self._explicit_ai_threshold is not None or self._explicit_real_threshold is not None:
            if self._explicit_ai_threshold is None or self._explicit_real_threshold is None:
                raise RuntimeError("Both ai_threshold and real_threshold must be set together.")
            return self._explicit_ai_threshold, self._explicit_real_threshold
        return vision_thresholds()

    def _unavailable_response(self, details: str) -> AuthenticityCheckResponse:
        return AuthenticityCheckResponse(
            status=AuthenticityStatus.MODEL_UNAVAILABLE,
            classification=AuthenticityClassification.MODEL_UNAVAILABLE,
            model_available=False,
            predicted_label=None,
            scores=None,
            confidence=None,
            model_name=self.model_name,
            model_version=self.model_version,
            device=self._device,
            calibrated=False,
            details=details,
        )

    def predict_tensor_batch(self, batch_tensor: Any) -> list[float]:
        """Run thread-safe `torch.inference_mode()` forward pass on `(B, 3, 336, 336)`."""
        if not self.load():
            raise RuntimeError(self._load_error or "Verified DDA model is unavailable.")

        import torch

        if batch_tensor.ndim == 3:
            batch_tensor = batch_tensor.unsqueeze(0)
        if batch_tensor.ndim != 4:
            raise ValueError(f"Expected 4D tensor batch (B, C, H, W), got shape {tuple(batch_tensor.shape)}.")

        device_obj = torch.device(self._device or "cpu")
        with self._infer_lock:
            self._model.eval()
            with torch.inference_mode():
                inputs = batch_tensor.to(device=device_obj, dtype=torch.float32)
                logits = self._model(inputs)
                raw_logits = [float(v) for v in logits.reshape(-1).detach().cpu().tolist()]

        for val in raw_logits:
            if not math.isfinite(val):
                raise RuntimeError("Non-finite logit encountered during DDA inference.")
        return raw_logits

    @staticmethod
    def logit_to_probabilities(logit: float) -> Tuple[float, float]:
        """Apply verified DDA polarity: sigmoid(logit) = P(AI), 1 - sigmoid(logit) = P(Real)."""
        import torch

        raw_ai_prob = float(torch.sigmoid(torch.tensor(logit, dtype=torch.float64)).item())
        ai_prob = max(0.0, min(1.0, round(raw_ai_prob, 4)))
        real_prob = max(0.0, min(1.0, round(1.0 - ai_prob, 4)))
        return ai_prob, real_prob

    def predict(self, image_bytes: bytes) -> AuthenticityCheckResponse:
        """Run DDA single-center-crop inference on validated original image bytes."""
        if not self.load():
            return self._unavailable_response(
                self._load_error or "Verified DDA authenticity model unavailable."
            )

        try:
            tensor = preprocess_bytes_for_dda(image_bytes)
            logits = self.predict_tensor_batch(tensor.unsqueeze(0))
            if not logits:
                raise RuntimeError("Empty logit output from DDA model.")

            ai_prob, real_prob = self.logit_to_probabilities(logits[0])
            scores = AuthenticityScores(ai_generated=ai_prob, real=real_prob)

            ai_threshold, real_threshold = self._resolve_thresholds()
            op_ai_threshold, op_real_threshold = vision_operational_thresholds()
            (
                status,
                classification,
                predicted_label,
                confidence,
                calibrated,
                details,
            ) = classify_probabilities(
                ai_prob,
                real_prob,
                ai_threshold=ai_threshold,
                real_threshold=real_threshold,
                device=self._device,
                operational_ai_threshold=op_ai_threshold,
                operational_real_threshold=op_real_threshold,
            )

            return AuthenticityCheckResponse(
                status=status,
                classification=classification,
                model_available=True,
                predicted_label=predicted_label,
                scores=scores,
                confidence=confidence,
                model_name=self.model_name,
                model_version=self.model_version,
                device=self._device,
                calibrated=calibrated,
                details=details,
            )
        except ApiError:
            raise
        except Exception as exc:
            logger.error("Error executing DDA authenticity inference: %s", exc, exc_info=True)
            return self._unavailable_response(
                f"Authenticity inference failed safely ({type(exc).__name__})."
            )


# Global singleton instance
_classifier_instance: Optional[AIGeneratedImageClassifier] = None
_singleton_lock = threading.Lock()


def get_classifier() -> AIGeneratedImageClassifier:
    """Dependency provider returning the process-wide classifier singleton."""
    global _classifier_instance
    if _classifier_instance is None:
        with _singleton_lock:
            if _classifier_instance is None:
                _classifier_instance = AIGeneratedImageClassifier()
    return _classifier_instance


def set_classifier(instance: Optional[AIGeneratedImageClassifier]) -> None:
    """Override or reset singleton (useful for isolated unit tests)."""
    global _classifier_instance
    with _singleton_lock:
        _classifier_instance = instance
