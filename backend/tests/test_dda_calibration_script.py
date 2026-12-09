"""Tests for the reproducible DDA dataset calibration and evaluation script."""

from __future__ import annotations

import csv
import io
import json
import unittest.mock as mock
from pathlib import Path

import pytest
import torch
import torch.nn as nn
from PIL import Image

from app.vision.authenticity.ai_classifier import AIGeneratedImageClassifier
from scripts.calibrate_dda_dataset import (
    compute_binary_metrics,
    compute_pr_auc,
    compute_roc_auc,
    evaluate_dual_threshold_outcomes,
    load_manifest,
    propose_dual_thresholds,
    run_calibration_pipeline,
)


def _write_jpeg(path: Path, color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    Image.new("RGB", (400, 400), color=color).save(buf, format="JPEG")
    path.write_bytes(buf.getvalue())


class _ColorAwareDummyModel(nn.Module):
    """Returns deterministic negative logits for blue-ish images and positive for red-ish."""

    def eval(self):  # type: ignore[override]
        return self

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Center channel means distinguish red (ch0 > ch2) vs blue (ch2 > ch0) cleanly.
        red_minus_blue = x[:, 0].mean(dim=(1, 2)) - x[:, 2].mean(dim=(1, 2))
        return (red_minus_blue * 2.0).unsqueeze(1)


def test_manifest_rejects_cross_split_group_and_hash_leakage(tmp_path: Path):
    img1 = tmp_path / "a.jpg"
    img2 = tmp_path / "b.jpg"
    _write_jpeg(img1, (20, 40, 220))
    _write_jpeg(img2, (25, 45, 215))

    manifest = tmp_path / "leak_group.csv"
    with manifest.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "sample_id",
                "image_path",
                "label",
                "source_category",
                "source_group_id",
                "split",
                "generator_or_device",
                "provenance_confidence",
                "capture_notes",
            ]
        )
        writer.writerow(["s1", str(img1), "real", "camera_original_real", "grp1", "calibration", "iPhone", "verified_original", ""])
        writer.writerow(["s2", str(img2), "real", "whatsapp_compressed_real", "grp1", "test", "iPhone", "verified_original", ""])

    with pytest.raises(ValueError, match="Split leakage detected for source_group_id"):
        load_manifest(manifest)

    # Exact duplicate file bytes across splits must also fail even with different group IDs.
    img_dup = tmp_path / "dup.jpg"
    img_dup.write_bytes(img1.read_bytes())
    manifest_dup = tmp_path / "leak_hash.json"
    manifest_dup.write_text(
        json.dumps(
            {
                "samples": [
                    {
                        "sample_id": "s1",
                        "image_path": str(img1),
                        "label": "real",
                        "source_category": "camera_original_real",
                        "source_group_id": "g1",
                        "split": "calibration",
                    },
                    {
                        "sample_id": "s2",
                        "image_path": str(img_dup),
                        "label": "real",
                        "source_category": "camera_original_real",
                        "source_group_id": "g2",
                        "split": "validation",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Exact duplicate image bytes span multiple splits"):
        load_manifest(manifest_dup)


def test_metrics_auc_and_dual_threshold_calibration():
    y_true = [0, 0, 0, 0, 1, 1, 1, 1]
    y_score = [0.05, 0.12, 0.25, 0.62, 0.58, 0.85, 0.92, 0.98]

    metrics = compute_binary_metrics(y_true, y_score, cutoff=0.5)
    assert metrics.tp == 4 and metrics.fn == 0 and metrics.tn == 3 and metrics.fp == 1
    assert metrics.fpr == 0.25
    assert metrics.fnr == 0.0
    assert compute_roc_auc(y_true, y_score) == 0.9375
    assert compute_pr_auc(y_true, y_score) is not None and compute_pr_auc(y_true, y_score) > 0.9

    t_ai, t_real, meta = propose_dual_thresholds(
        y_true,
        y_score,
        max_real_fpr=0.0,
        max_ai_fnr=0.0,
    )
    # Must avoid flagging the 0.62 real outlier while clearing real <= (1 - t_real) without missing 0.58 AI
    assert t_ai == 0.63
    assert t_real == 0.50 or (t_real is not None and 1.0 - t_real < 0.58)
    assert meta["proposed_vision_ai_threshold"] == t_ai

    outcomes = evaluate_dual_threshold_outcomes(
        y_true, y_score, ai_threshold=t_ai, real_threshold=t_real
    )
    assert outcomes["real_flagged_fp"] == 0
    assert outcomes["ai_cleared_fn"] == 0
    assert outcomes["real_inconclusive"] >= 1


def test_end_to_end_calibration_pipeline_with_synthetic_manifest(tmp_path: Path):
    rows = []
    for idx, split in enumerate(("calibration", "calibration", "validation", "test")):
        real_path = tmp_path / f"{split}_real_{idx}.jpg"
        ai_path = tmp_path / f"{split}_ai_{idx}.jpg"
        _write_jpeg(real_path, (10 + idx, 30, 220))
        _write_jpeg(ai_path, (230, 30, 10 + idx))
        rows.append(
            {
                "sample_id": f"{split}_real_{idx}",
                "image_path": str(real_path),
                "label": "real",
                "source_category": "camera_original_real",
                "source_group_id": f"grp_real_{split}_{idx}",
                "split": split,
            }
        )
        rows.append(
            {
                "sample_id": f"{split}_ai_{idx}",
                "image_path": str(ai_path),
                "label": "ai_generated",
                "source_category": "ai_generated_civic",
                "source_group_id": f"grp_ai_{split}_{idx}",
                "split": split,
            }
        )

    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"samples": rows}), encoding="utf-8")

    fake_ckpt = tmp_path / "DDA_ckpt.pth"
    fake_ckpt.write_bytes(b"ok")
    clf = AIGeneratedImageClassifier(checkpoint_path=fake_ckpt, device="cpu")

    with mock.patch(
        "app.vision.authenticity.ai_classifier.load_verified_dda_checkpoint",
        return_value=(_ColorAwareDummyModel(), {"tensor_count": 537, "param_count": 307_515_393}),
    ):
        report = run_calibration_pipeline(manifest, max_tiles=9, max_real_fpr=0.0, max_ai_fnr=0.0, classifier=clf)

    assert report["sample_count"] == 8
    assert report["threshold_calibration_center"]["calibrated"] is True
    assert set(report["evaluation"].keys()) == {"calibration", "validation", "test"}
    test_center = report["evaluation"]["test"]["strategies"]["center"]["aggregations"]["mean"]
    assert test_center["accuracy"] == 1.0
    assert test_center["roc_auc"] == 1.0

