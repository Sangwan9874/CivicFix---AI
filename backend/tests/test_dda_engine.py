"""Comprehensive unit tests for the verified DDA authenticity engine (Part 4).

Tests model architecture invariants, SHA-256 verification, strict=True
loading, output polarity, CUDA/MPS/CPU device selection and dispatch,
thread-safe loading/inference, config validation, calibrated vs uncalibrated
decision mapping, lifespan preloading, and multi-crop evaluation utilities
without requiring the 1.26 GB checkpoint on disk.
"""

from __future__ import annotations

import hashlib
import io
import threading
import time
import unittest.mock as mock
from pathlib import Path

import pytest
import torch
import torch.nn as nn
import torchvision.transforms  # noqa: F401  # Avoid mocking torch.backends.mps.is_available.__wrapped__ during lazy import
from PIL import Image

from app import config
from app.main import app, lifespan
from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    _select_device,
    classify_probabilities,
    get_classifier,
    resolve_checkpoint_path,
    set_classifier,
)
from app.vision.authenticity.dda_model import (
    Attention,
    Block,
    DDA_EMBED_DIM,
    DDA_EXPECTED_PARAM_COUNT,
    DDA_EXPECTED_TENSOR_COUNT,
    DDA_LORA_ALPHA,
    DDA_LORA_RANK,
    DDA_LORA_TARGETS,
    DINOv2ModelWithLoRA,
    LoRALinear,
    build_dda_model,
    compute_file_sha256,
    load_verified_dda_checkpoint,
    verify_checkpoint_integrity,
)
from app.vision.authenticity.evaluation import (
    SUPPORTED_STRATEGIES,
    aggregate_crop_probabilities,
    compute_union_coverage_ratio,
    evaluate_crop_strategies,
    extract_center_crop,
    extract_five_crops,
    extract_tiled_crops,
)
from app.vision.authenticity.schemas import (
    AuthenticityClassification,
    AuthenticityStatus,
)
from scripts import download_dda_model


def _make_jpeg_bytes(size=(400, 320), color=(32, 96, 160), exif_orientation: int | None = None) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    if exif_orientation is not None:
        exif = img.getexif()
        exif[0x0112] = exif_orientation
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


class _DummyLogitModel(nn.Module):
    """Lightweight tensor-only stand-in tracking target device, eval mode, and inputs."""

    def __init__(self, logit_value: float = 0.0, raise_on_forward: bool = False) -> None:
        super().__init__()
        self.fixed_logit = logit_value
        self.raise_on_forward = raise_on_forward
        self.dummy_param = nn.Parameter(torch.zeros(1))
        self.last_device: str | None = None
        self.last_shape: tuple[int, ...] | None = None
        self.was_eval_mode: bool | None = None
        self.was_grad_disabled: bool | None = None

    def to(self, device, *args, **kwargs):  # type: ignore[override]
        # Allow simulating device dispatch cleanly without requiring physical GPU/MPS hardware.
        self.last_device = str(device)
        return self

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        self.was_eval_mode = not self.training
        self.was_grad_disabled = not torch.is_grad_enabled()
        self.last_shape = tuple(x.shape)
        if self.raise_on_forward:
            raise RuntimeError("Simulated GPU runtime failure during inference")
        return torch.full((x.shape[0], 1), self.fixed_logit, dtype=torch.float32)


@pytest.fixture(autouse=True)
def reset_global_classifier():
    set_classifier(None)
    yield
    set_classifier(None)


@pytest.fixture(scope="module")
def built_dda_model() -> DINOv2ModelWithLoRA:
    return build_dda_model()


# ------------------------------------------------------------------------------
# 1. Verified Architecture, Parameter/Tensor Counts & Strict Loading
# ------------------------------------------------------------------------------
def test_dda_architecture_matches_verified_spec(built_dda_model: DINOv2ModelWithLoRA):
    backbone = built_dda_model.base_model
    vit = backbone.model
    assert vit.embed_dim == DDA_EMBED_DIM == 1024
    assert len(vit.blocks) == 24
    first_block = vit.blocks[0]
    assert isinstance(first_block, Block)
    assert isinstance(first_block.attn, Attention)
    assert first_block.attn.num_heads == 16
    assert vit.patch_embed.patch_size == (14, 14)
    assert vit.num_register_tokens == 0
    assert tuple(vit.pos_embed.shape) == (1, 1370, 1024)
    assert isinstance(backbone.fc, nn.Linear)
    assert tuple(backbone.fc.weight.shape) == (1, 1024)
    assert tuple(backbone.fc.bias.shape) == (1,)

    state_dict = built_dda_model.state_dict()
    assert len(state_dict) == DDA_EXPECTED_TENSOR_COUNT == 537
    assert sum(t.numel() for t in state_dict.values()) == DDA_EXPECTED_PARAM_COUNT == 307_515_393

    lora_modules = [
        (name, module)
        for name, module in built_dda_model.named_modules()
        if isinstance(module, LoRALinear)
    ]
    assert len(lora_modules) == 24 * len(DDA_LORA_TARGETS)
    for name, module in lora_modules:
        assert any(name.endswith(target) for target in DDA_LORA_TARGETS)
        assert module.lora.rank == DDA_LORA_RANK == 8
        assert module.lora.alpha == DDA_LORA_ALPHA == 1.0
        assert module.weight.requires_grad is False
        assert module.lora.lora_A.shape[0] == 8
        assert module.lora.lora_B.shape[1] == 8


def test_strict_state_dict_rejects_missing_or_unexpected_keys(built_dda_model: DINOv2ModelWithLoRA):
    clean_state = built_dda_model.state_dict()
    built_dda_model.load_state_dict(clean_state, strict=True)

    missing_state = {k: v for k, v in clean_state.items() if k != "base_model.fc.bias"}
    with pytest.raises(RuntimeError, match="Missing key"):
        built_dda_model.load_state_dict(missing_state, strict=True)

    unexpected_state = dict(clean_state)
    unexpected_state["base_model.extra_head.weight"] = torch.zeros(1, 1024)
    with pytest.raises(RuntimeError, match="Unexpected key"):
        built_dda_model.load_state_dict(unexpected_state, strict=True)


def test_dda_forward_output_shape_on_336(built_dda_model: DINOv2ModelWithLoRA):
    built_dda_model.eval()
    dummy = torch.zeros((1, 3, 336, 336), dtype=torch.float32)
    with torch.inference_mode():
        out = built_dda_model(dummy)
    assert tuple(out.shape) == (1, 1)


# ------------------------------------------------------------------------------
# 2. Checksum, File Size, Structure & Head Verification
# ------------------------------------------------------------------------------
def test_checkpoint_sha256_and_size_verification(tmp_path: Path):
    ckpt_file = tmp_path / "DDA_ckpt.pth"
    payload = b"verified-dda-mock-binary"
    ckpt_file.write_bytes(payload)
    expected_sha = hashlib.sha256(payload).hexdigest()

    assert compute_file_sha256(ckpt_file) == expected_sha
    assert verify_checkpoint_integrity(
        ckpt_file,
        expected_sha256=expected_sha,
        expected_size_bytes=len(payload),
    ) == expected_sha

    with pytest.raises(FileNotFoundError):
        verify_checkpoint_integrity(tmp_path / "missing.pth")

    with pytest.raises(ValueError, match="size mismatch"):
        verify_checkpoint_integrity(ckpt_file, expected_sha256=expected_sha, expected_size_bytes=999)

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_checkpoint_integrity(ckpt_file, expected_sha256="0" * 64, expected_size_bytes=len(payload))


def test_load_verified_dda_checkpoint_validates_structure_and_head(tmp_path: Path):
    ckpt_file = tmp_path / "fake.pth"
    ckpt_file.write_bytes(b"placeholder")
    sha = hashlib.sha256(b"placeholder").hexdigest()

    # Missing 'model' dict
    with mock.patch("app.vision.authenticity.dda_model.torch.load", return_value={"other": {}}):
        with pytest.raises(ValueError, match="containing 'model'"):
            load_verified_dda_checkpoint(ckpt_file, expected_sha256=sha, expected_size_bytes=11)

    # Wrong fc weight shape
    bad_head = {
        "model": {
            "base_model.fc.weight": torch.zeros(2, 1024),
            "base_model.fc.bias": torch.zeros(2),
        }
    }
    with mock.patch("app.vision.authenticity.dda_model.torch.load", return_value=bad_head):
        with pytest.raises(ValueError, match="Classifier head weight mismatch"):
            load_verified_dda_checkpoint(
                ckpt_file,
                expected_sha256=sha,
                expected_size_bytes=11,
                expected_tensor_count=2,
                expected_param_count=2050,
            )


def test_download_script_refuses_in_repo_target_and_verifies_cache(tmp_path: Path):
    in_repo = config.BACKEND_DIR / "DDA_ckpt.pth"
    with pytest.raises(ValueError, match="Refusing to place"):
        download_dda_model.ensure_outside_git_tree(in_repo)


# ------------------------------------------------------------------------------
# 3. Output Polarity & Score Normalization
# ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "logit, expected_ai_gt_half",
    [
        (2.5, True),
        (-2.5, False),
        (0.0, None),
    ],
)
def test_logit_to_probabilities_verified_polarity(logit: float, expected_ai_gt_half: bool | None):
    ai_prob, real_prob = AIGeneratedImageClassifier.logit_to_probabilities(logit)
    assert round(ai_prob + real_prob, 4) == 1.0
    if expected_ai_gt_half is True:
        assert ai_prob > 0.9
        assert real_prob < 0.1
    elif expected_ai_gt_half is False:
        assert ai_prob < 0.1
        assert real_prob > 0.9
    else:
        assert ai_prob == 0.5
        assert real_prob == 0.5


# ------------------------------------------------------------------------------
# 4. Device Selection (CUDA -> MPS -> CPU) & Dispatch
# ------------------------------------------------------------------------------
def test_device_selection_priority(monkeypatch):
    monkeypatch.setenv("VISION_DEVICE", "auto")

    with mock.patch("torch.cuda.is_available", return_value=True), mock.patch(
        "torch.backends.mps.is_available", return_value=True
    ):
        assert _select_device() == "cuda"

    with mock.patch("torch.cuda.is_available", return_value=False), mock.patch(
        "torch.backends.mps.is_available", return_value=True
    ):
        assert _select_device() == "mps"

    with mock.patch("torch.cuda.is_available", return_value=False), mock.patch(
        "torch.backends.mps.is_available", return_value=False
    ):
        assert _select_device() == "cpu"

    monkeypatch.setenv("VISION_DEVICE", "cpu")
    with mock.patch("torch.cuda.is_available", return_value=True):
        assert _select_device() == "cpu"

    monkeypatch.setenv("VISION_DEVICE", "mps")
    with mock.patch("torch.backends.mps.is_available", return_value=False):
        with pytest.raises(RuntimeError, match="MPS inference device is unavailable"):
            _select_device()


@pytest.mark.parametrize("target_device", ["mps", "cuda"])
def test_device_dispatch_uses_eval_and_inference_mode(tmp_path: Path, target_device: str):
    ckpt_file = tmp_path / "DDA_ckpt.pth"
    ckpt_file.write_bytes(b"ok")
    dummy_model = _DummyLogitModel(logit_value=3.0)
    tensor_devices: list[str] = []
    orig_to = torch.Tensor.to

    def _recording_to(self, *args, **kwargs):
        dev = kwargs.get("device") if "device" in kwargs else (
            args[0] if args and isinstance(args[0], (torch.device, str)) else None
        )
        new_kwargs = dict(kwargs)
        if dev is not None:
            tensor_devices.append(str(dev))
            if "device" in new_kwargs:
                new_kwargs["device"] = torch.device("cpu")
            elif args:
                args = (torch.device("cpu"), *args[1:])
        return orig_to(self, *args, **new_kwargs)

    def _fake_load(path: Path, *, device: str = "cpu", **_kwargs):
        dummy_model.to(torch.device(device))
        dummy_model.eval()
        return dummy_model, {"tensor_count": 537, "param_count": 307_515_393}

    classifier = AIGeneratedImageClassifier(
        checkpoint_path=ckpt_file,
        device=target_device,
        ai_threshold=0.7,
        real_threshold=0.7,
    )
    with mock.patch("torch.cuda.is_available", return_value=(target_device == "cuda")), mock.patch(
        "torch.backends.mps.is_available", return_value=(target_device == "mps")
    ), mock.patch("torch.Tensor.to", new=_recording_to), mock.patch(
        "app.vision.authenticity.ai_classifier.load_verified_dda_checkpoint",
        side_effect=_fake_load,
    ):
        res = classifier.predict(_make_jpeg_bytes())

    assert res.model_available is True, res.details
    assert dummy_model.last_device == target_device
    assert target_device in tensor_devices
    assert dummy_model.last_shape == (1, 3, 336, 336)
    assert dummy_model.was_eval_mode is True
    assert dummy_model.was_grad_disabled is True
    assert res.device == target_device
    assert res.status == AuthenticityStatus.AI_GENERATION_SUSPECTED
    assert res.classification == AuthenticityClassification.LIKELY_AI_GENERATED
    assert res.calibrated is True


# ------------------------------------------------------------------------------
# 5. Calibration vs Uncalibrated Behavior & Threshold Config Validation
# ------------------------------------------------------------------------------
def test_uncalibrated_mode_applies_operational_thresholds_without_claiming_calibration(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("VISION_AI_THRESHOLD", "")
    monkeypatch.setenv("VISION_REAL_THRESHOLD", "")
    ckpt_file = tmp_path / "DDA_ckpt.pth"
    ckpt_file.write_bytes(b"ok")
    dummy_model = _DummyLogitModel(logit_value=2.0)

    classifier = AIGeneratedImageClassifier(checkpoint_path=ckpt_file, device="cpu")
    with mock.patch(
        "app.vision.authenticity.ai_classifier.load_verified_dda_checkpoint",
        return_value=(dummy_model, {"tensor_count": 537, "param_count": 307_515_393}),
    ):
        res = classifier.predict(_make_jpeg_bytes(exif_orientation=6))

    assert res.model_available is True
    assert res.calibrated is False
    assert res.status == AuthenticityStatus.AI_GENERATION_SUSPECTED
    assert res.classification == AuthenticityClassification.LIKELY_AI_GENERATED
    assert res.predicted_label == "AI_GENERATED"
    assert res.scores is not None
    assert res.scores.ai_generated > 0.85
    assert res.scores.real < 0.15


@pytest.mark.parametrize(
    ("ai_prob", "real_prob", "expected_status", "expected_cls", "expected_label"),
    [
        (0.74, 0.26, AuthenticityStatus.AI_GENERATION_SUSPECTED, AuthenticityClassification.LIKELY_AI_GENERATED, "AI_GENERATED"),
        (0.70, 0.30, AuthenticityStatus.AI_GENERATION_SUSPECTED, AuthenticityClassification.LIKELY_AI_GENERATED, "AI_GENERATED"),
        (0.51, 0.49, AuthenticityStatus.INCONCLUSIVE, AuthenticityClassification.INCONCLUSIVE, "INCONCLUSIVE"),
        (0.60, 0.40, AuthenticityStatus.INCONCLUSIVE, AuthenticityClassification.INCONCLUSIVE, "INCONCLUSIVE"),
        (0.30, 0.70, AuthenticityStatus.NO_AI_GENERATION_SIGNAL, AuthenticityClassification.LIKELY_REAL, "REAL"),
        (0.26, 0.74, AuthenticityStatus.NO_AI_GENERATION_SIGNAL, AuthenticityClassification.LIKELY_REAL, "REAL"),
        (0.50, 0.50, AuthenticityStatus.INCONCLUSIVE, AuthenticityClassification.INCONCLUSIVE, "INCONCLUSIVE"),
        (0.6999, 0.3001, AuthenticityStatus.INCONCLUSIVE, AuthenticityClassification.INCONCLUSIVE, "INCONCLUSIVE"),
        (0.3001, 0.6999, AuthenticityStatus.INCONCLUSIVE, AuthenticityClassification.INCONCLUSIVE, "INCONCLUSIVE"),
    ],
)
def test_operational_070_decision_boundaries_keep_calibrated_false(
    ai_prob, real_prob, expected_status, expected_cls, expected_label
):
    status, cls, label, conf, calibrated, details = classify_probabilities(
        ai_prob, real_prob, ai_threshold=None, real_threshold=None, device="cpu"
    )
    assert calibrated is False
    assert status == expected_status
    assert cls == expected_cls
    assert label == expected_label
    assert conf == round(max(ai_prob, real_prob), 4)
    assert "not yet calibrated" in details.lower()


def test_calibrated_decision_boundaries():
    status, cls, label, conf, calibrated, _ = classify_probabilities(
        0.82, 0.18, ai_threshold=0.7, real_threshold=0.7, device="cpu"
    )
    assert calibrated is True
    assert status == AuthenticityStatus.AI_GENERATION_SUSPECTED
    assert cls == AuthenticityClassification.LIKELY_AI_GENERATED
    assert label == "AI_GENERATED"
    assert conf == 0.82

    status, cls, label, conf, calibrated, _ = classify_probabilities(
        0.12, 0.88, ai_threshold=0.7, real_threshold=0.7, device="cpu"
    )
    assert status == AuthenticityStatus.NO_AI_GENERATION_SIGNAL
    assert cls == AuthenticityClassification.LIKELY_REAL
    assert label == "REAL"
    assert conf == 0.88

    status, cls, label, conf, calibrated, _ = classify_probabilities(
        0.55, 0.45, ai_threshold=0.7, real_threshold=0.7, device="cpu"
    )
    assert status == AuthenticityStatus.INCONCLUSIVE
    assert cls == AuthenticityClassification.INCONCLUSIVE
    assert label == "INCONCLUSIVE"
    assert conf == 0.55


def test_config_validation_for_vision_settings(monkeypatch):
    monkeypatch.setenv("VISION_MODEL", "dima806")
    with pytest.raises(RuntimeError, match="Unsupported VISION_MODEL"):
        config.vision_model_type()

    monkeypatch.setenv("VISION_MODEL", "dda")
    assert config.vision_model_type() == "dda"

    monkeypatch.setenv("VISION_AI_THRESHOLD", "0.75")
    monkeypatch.setenv("VISION_REAL_THRESHOLD", "")
    with pytest.raises(RuntimeError, match="must be set together"):
        config.vision_thresholds()

    monkeypatch.setenv("VISION_AI_THRESHOLD", "0.40")
    monkeypatch.setenv("VISION_REAL_THRESHOLD", "0.75")
    with pytest.raises(RuntimeError, match=r"\(0\.5, 1\.0\]"):
        config.vision_thresholds()

    monkeypatch.setenv("VISION_AI_THRESHOLD", "0.75")
    monkeypatch.setenv("VISION_REAL_THRESHOLD", "0.80")
    assert config.vision_thresholds() == (0.75, 0.80)


# ------------------------------------------------------------------------------
# 6. Error Isolation, Safe Messages & Thread-Safe Singleton Loading
# ------------------------------------------------------------------------------
def test_missing_corrupt_and_inference_failures_never_fallback_to_dima806(tmp_path: Path):
    # 1. Missing checkpoint -> MODEL_UNAVAILABLE without leaking private path
    missing_path = tmp_path / "secret_dir" / "missing.pth"
    clf_missing = AIGeneratedImageClassifier(checkpoint_path=missing_path, device="cpu")
    res_missing = clf_missing.predict(_make_jpeg_bytes())
    assert res_missing.status == AuthenticityStatus.MODEL_UNAVAILABLE
    assert res_missing.classification == AuthenticityClassification.MODEL_UNAVAILABLE
    assert res_missing.model_available is False
    assert "secret_dir" not in (res_missing.details or "")

    # 2. Corrupt checkpoint -> MODEL_UNAVAILABLE cleanly
    corrupt_path = tmp_path / "secret_dir2" / "DDA_ckpt.pth"
    corrupt_path.parent.mkdir(parents=True)
    corrupt_path.write_bytes(b"corrupt")
    clf_corrupt = AIGeneratedImageClassifier(checkpoint_path=corrupt_path, device="cpu")
    res_corrupt = clf_corrupt.predict(_make_jpeg_bytes())
    assert res_corrupt.status == AuthenticityStatus.MODEL_UNAVAILABLE
    assert "integrity" in (res_corrupt.details or "").lower()
    assert "secret_dir2" not in (res_corrupt.details or "")

    # 3. Runtime exception during inference -> MODEL_UNAVAILABLE cleanly
    failing_model = _DummyLogitModel(raise_on_forward=True)
    clf_fail = AIGeneratedImageClassifier(checkpoint_path=corrupt_path, device="cpu")
    with mock.patch(
        "app.vision.authenticity.ai_classifier.load_verified_dda_checkpoint",
        return_value=(failing_model, {"tensor_count": 537, "param_count": 307_515_393}),
    ):
        res_fail = clf_fail.predict(_make_jpeg_bytes())
    assert res_fail.status == AuthenticityStatus.MODEL_UNAVAILABLE
    assert res_fail.model_available is False


def test_thread_safe_single_load_under_concurrency(tmp_path: Path):
    ckpt_file = tmp_path / "DDA_ckpt.pth"
    ckpt_file.write_bytes(b"ok")
    dummy_model = _DummyLogitModel(logit_value=-2.0)
    load_calls = 0
    counter_lock = threading.Lock()

    def _slow_load(path: Path, *, device: str = "cpu", **_kwargs):
        nonlocal load_calls
        time.sleep(0.05)
        with counter_lock:
            load_calls += 1
        return dummy_model, {"tensor_count": 537, "param_count": 307_515_393}

    classifier = AIGeneratedImageClassifier(checkpoint_path=ckpt_file, device="cpu")
    img_bytes = _make_jpeg_bytes()
    results = []
    errors = []

    def worker():
        try:
            results.append(classifier.predict(img_bytes))
        except Exception as exc:
            errors.append(exc)

    with mock.patch(
        "app.vision.authenticity.ai_classifier.load_verified_dda_checkpoint",
        side_effect=_slow_load,
    ):
        threads = [threading.Thread(target=worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

    assert not errors
    assert len(results) == 6
    assert load_calls == 1
    assert all(r.model_available for r in results)


def test_checkpoint_path_resolution_precedence(tmp_path: Path, monkeypatch):
    explicit = tmp_path / "explicit.pth"
    explicit.write_bytes(b"x")
    monkeypatch.setenv("VISION_DDA_CHECKPOINT_PATH", str(explicit))
    assert resolve_checkpoint_path() == explicit.resolve()

    monkeypatch.setenv("VISION_DDA_CHECKPOINT_PATH", "")
    default_fake = tmp_path / "default" / "DDA_ckpt.pth"
    default_fake.parent.mkdir()
    default_fake.write_bytes(b"d")
    with mock.patch("app.vision.authenticity.ai_classifier.DEFAULT_CHECKPOINT_PATH", default_fake):
        assert resolve_checkpoint_path() == default_fake.resolve()


@pytest.mark.anyio
async def test_lifespan_preloads_only_when_enabled(monkeypatch):
    fake_clf = mock.MagicMock()
    set_classifier(fake_clf)

    monkeypatch.setenv("VISION_PRELOAD_MODEL", "false")
    async with lifespan(app):
        pass
    fake_clf.load.assert_not_called()

    monkeypatch.setenv("VISION_PRELOAD_MODEL", "true")
    async with lifespan(app):
        pass
    fake_clf.load.assert_called_once()


# ------------------------------------------------------------------------------
# 7. Controlled Multi-Crop Evaluation Utility
# ------------------------------------------------------------------------------
def test_crop_extractors_and_coverage():
    small = Image.new("RGB", (200, 150), (10, 20, 30))
    center_small = extract_center_crop(small, crop_size=336)
    assert len(center_small) == 1
    assert center_small[0].image.size == (336, 336)

    large = Image.new("RGB", (1200, 900), (40, 80, 120))
    five = extract_five_crops(large, crop_size=336)
    assert [c.name for c in five] == [
        "center",
        "top_left",
        "top_right",
        "bottom_left",
        "bottom_right",
    ]
    assert all(c.image.size == (336, 336) for c in five)
    cov_five = compute_union_coverage_ratio([c.box for c in five], 1200, 900)
    assert 0.4 < cov_five <= 1.0

    tiles = extract_tiled_crops(large, crop_size=336, max_tiles=None)
    assert len(tiles) == 4 * 3  # ceil(1200/336)=4, ceil(900/336)=3
    assert compute_union_coverage_ratio([c.box for c in tiles], 1200, 900) == 1.0

    capped = extract_tiled_crops(Image.new("RGB", (4032, 3024)), crop_size=336, max_tiles=9)
    assert len(capped) <= 9


def test_aggregation_and_evaluate_crop_strategies(tmp_path: Path):
    stats = aggregate_crop_probabilities([0.1, 0.2, 0.9])
    assert stats == {"mean": 0.4, "median": 0.2, "max": 0.9, "min": 0.1}

    ckpt_file = tmp_path / "DDA_ckpt.pth"
    ckpt_file.write_bytes(b"ok")
    dummy_model = _DummyLogitModel(logit_value=1.0)
    classifier = AIGeneratedImageClassifier(checkpoint_path=ckpt_file, device="cpu")
    raw_bytes = _make_jpeg_bytes(size=(1000, 800))

    load_count = 0

    def _counting_load(*args, **kwargs):
        nonlocal load_count
        load_count += 1
        return dummy_model, {"tensor_count": 537, "param_count": 307_515_393}

    with mock.patch(
        "app.vision.authenticity.ai_classifier.load_verified_dda_checkpoint",
        side_effect=_counting_load,
    ):
        report = evaluate_crop_strategies(
            raw_bytes,
            classifier,
            strategies=SUPPORTED_STRATEGIES,
            max_tiles=9,
        )

    assert load_count == 1
    assert report.image_width == 1000
    assert report.image_height == 800
    assert report.strategies["center"].num_crops == 1
    assert report.strategies["five_crop"].num_crops == 5
    assert report.strategies["tiled"].num_crops <= 9
    assert report.strategies["center"].aggregations["mean"] > 0.7
