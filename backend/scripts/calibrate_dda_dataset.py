"""Reproducible DDA crop-strategy evaluator and dual-threshold calibrator.

Reads a verified CSV or JSON manifest containing `real` vs `ai_generated` labels,
enforces duplicate and `source_group_id` split-leakage guards, evaluates single
center crop, 5-crop, and tiled-crop aggregations via `evaluation.py`, and proposes
conservative citizen-safety dual thresholds (`VISION_AI_THRESHOLD`,
`VISION_REAL_THRESHOLD`) fitted strictly on the `calibration` split before
evaluating frozen thresholds on untouched `validation` and `test` splits.

Usage (from backend/):
    python -m scripts.calibrate_dda_dataset calibration/manifest.csv
    python -m scripts.calibrate_dda_dataset calibration/manifest.json --max-real-fpr 0.01 --output-json /tmp/dda_cal.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from app.vision.authenticity.ai_classifier import AIGeneratedImageClassifier
from app.vision.authenticity.evaluation import (
    SUPPORTED_STRATEGIES,
    evaluate_crop_strategies,
)

VALID_LABELS = frozenset({"real", "ai_generated"})
VALID_SPLITS = frozenset({"calibration", "validation", "test"})
AGGREGATION_NAMES = ("mean", "median", "max", "min")


@dataclass(frozen=True)
class ManifestRecord:
    """Validated labelled image record for DDA calibration."""

    sample_id: str
    image_path: Path
    label: str
    source_category: str
    source_group_id: str
    split: str
    generator_or_device: str
    provenance_confidence: str
    capture_notes: str
    sha256: str


@dataclass(frozen=True)
class BinaryMetrics:
    """Classification metrics computed at one probability cutoff."""

    count: int
    tp: int
    fp: int
    tn: int
    fn: int
    accuracy: float
    precision: float
    recall: float
    f1: float
    fpr: Optional[float]
    fnr: Optional[float]
    roc_auc: Optional[float]
    pr_auc: Optional[float]


def _resolve_image_path(raw_path: str, manifest_dir: Path) -> Path:
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    rel_to_manifest = (manifest_dir / candidate).resolve()
    if rel_to_manifest.is_file():
        return rel_to_manifest
    return candidate.resolve()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(manifest_path: Path) -> List[ManifestRecord]:
    """Load CSV or JSON manifest and enforce strict label and leakage validation."""
    resolved = manifest_path.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Manifest file not found: {resolved}")

    suffix = resolved.suffix.lower()
    raw_rows: List[dict[str, Any]]
    if suffix == ".csv":
        with resolved.open("r", encoding="utf-8", newline="") as handle:
            filtered = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
            raw_rows = list(csv.DictReader(filtered))
    elif suffix == ".json":
        payload = json.loads(resolved.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            raw_rows = list(payload.get("samples", []))
        elif isinstance(payload, list):
            raw_rows = payload
        else:
            raise ValueError("JSON manifest must be a list of records or object with 'samples'.")
    else:
        raise ValueError(f"Unsupported manifest extension {suffix!r}; use .csv or .json.")

    if not raw_rows:
        raise ValueError("Manifest contains zero labelled image samples.")

    records: List[ManifestRecord] = []
    seen_ids: set[str] = set()
    group_splits: dict[str, set[str]] = defaultdict(set)
    sha_splits: dict[str, set[str]] = defaultdict(set)

    for idx, row in enumerate(raw_rows, start=1):
        sample_id = str(row.get("sample_id") or "").strip()
        if not sample_id:
            raise ValueError(f"Row {idx} is missing sample_id.")
        if sample_id in seen_ids:
            raise ValueError(f"Duplicate sample_id detected: {sample_id!r}")
        seen_ids.add(sample_id)

        label = str(row.get("label") or "").strip().lower()
        if label not in VALID_LABELS:
            raise ValueError(
                f"Sample {sample_id!r} has invalid label {label!r}; expected {sorted(VALID_LABELS)}."
            )

        split = str(row.get("split") or "").strip().lower()
        if split not in VALID_SPLITS:
            raise ValueError(
                f"Sample {sample_id!r} has invalid split {split!r}; expected {sorted(VALID_SPLITS)}."
            )

        raw_img_path = str(row.get("image_path") or "").strip()
        if not raw_img_path:
            raise ValueError(f"Sample {sample_id!r} is missing image_path.")
        img_path = _resolve_image_path(raw_img_path, resolved.parent)
        if not img_path.is_file():
            raise FileNotFoundError(f"Sample {sample_id!r} image file not found: {img_path}")

        source_category = str(row.get("source_category") or "unspecified").strip()
        source_group_id = str(row.get("source_group_id") or sample_id).strip()
        sha = _sha256_file(img_path)

        group_splits[source_group_id].add(split)
        sha_splits[sha].add(split)

        records.append(
            ManifestRecord(
                sample_id=sample_id,
                image_path=img_path,
                label=label,
                source_category=source_category,
                source_group_id=source_group_id,
                split=split,
                generator_or_device=str(row.get("generator_or_device") or "").strip(),
                provenance_confidence=str(row.get("provenance_confidence") or "").strip(),
                capture_notes=str(row.get("capture_notes") or "").strip(),
                sha256=sha,
            )
        )

    leaked_groups = {g: sorted(s) for g, s in group_splits.items() if len(s) > 1}
    if leaked_groups:
        raise ValueError(f"Split leakage detected for source_group_id: {leaked_groups}")

    leaked_hashes = {h[:12]: sorted(s) for h, s in sha_splits.items() if len(s) > 1}
    if leaked_hashes:
        raise ValueError(f"Exact duplicate image bytes span multiple splits: {leaked_hashes}")

    return records


def compute_roc_auc(y_true: Sequence[int], y_score: Sequence[float]) -> Optional[float]:
    """Compute exact Mann-Whitney U ROC-AUC with average-rank tie handling."""
    positives = [s for y, s in zip(y_true, y_score) if y == 1]
    negatives = [s for y, s in zip(y_true, y_score) if y == 0]
    if not positives or not negatives:
        return None

    wins = 0.0
    for pos_score in positives:
        for neg_score in negatives:
            if pos_score > neg_score:
                wins += 1.0
            elif pos_score == neg_score:
                wins += 0.5
    return round(wins / (len(positives) * len(negatives)), 4)


def compute_pr_auc(y_true: Sequence[int], y_score: Sequence[float]) -> Optional[float]:
    """Compute step-wise average precision (PR-AUC) for positive class `ai_generated`."""
    total_pos = sum(y_true)
    if total_pos == 0 or total_pos == len(y_true):
        return None

    paired = sorted(zip(y_score, y_true), key=lambda pair: pair[0], reverse=True)
    tp = 0
    ap = 0.0
    for rank, (_, y) in enumerate(paired, start=1):
        if y == 1:
            tp += 1
            ap += tp / rank
    return round(ap / total_pos, 4)


def compute_binary_metrics(
    y_true: Sequence[int],
    y_score: Sequence[float],
    *,
    cutoff: float = 0.5,
) -> BinaryMetrics:
    """Compute confusion counts, rates, F1, ROC-AUC, and PR-AUC at `cutoff`."""
    tp = fp = tn = fn = 0
    for y, score in zip(y_true, y_score):
        pred = 1 if score >= cutoff else 0
        if y == 1 and pred == 1:
            tp += 1
        elif y == 0 and pred == 1:
            fp += 1
        elif y == 0 and pred == 0:
            tn += 1
        else:
            fn += 1

    total = len(y_true)
    accuracy = round((tp + tn) / total, 4) if total else 0.0
    precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) else None
    fnr = round(fn / (fn + tp), 4) if (fn + tp) else None

    return BinaryMetrics(
        count=total,
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        accuracy=accuracy,
        precision=precision,
        recall=recall,
        f1=f1,
        fpr=fpr,
        fnr=fnr,
        roc_auc=compute_roc_auc(y_true, y_score),
        pr_auc=compute_pr_auc(y_true, y_score),
    )


def propose_dual_thresholds(
    cal_y_true: Sequence[int],
    cal_ai_scores: Sequence[float],
    *,
    max_real_fpr: float = 0.01,
    max_ai_fnr: float = 0.05,
) -> Tuple[Optional[float], Optional[float], dict[str, Any]]:
    """Select conservative `(VISION_AI_THRESHOLD, VISION_REAL_THRESHOLD)` on calibration only.

    - `t_ai` ensures false-positive rate on genuine real images stays `<= max_real_fpr`.
    - `t_real` ensures AI images cleared as `LIKELY_REAL` (`1 - ai_prob >= t_real`)
      have false-negative rate `<= max_ai_fnr`.
    - Remaining intermediate images stay `INCONCLUSIVE`.
    """
    real_scores = sorted(s for y, s in zip(cal_y_true, cal_ai_scores) if y == 0)
    ai_scores = sorted(s for y, s in zip(cal_y_true, cal_ai_scores) if y == 1)
    if not real_scores or not ai_scores:
        return None, None, {"status": "insufficient_classes"}

    best_t_ai: Optional[float] = None
    best_recall = -1.0
    candidates = [round(step / 100.0, 2) for step in range(51, 100)]
    for t_ai in candidates:
        real_fps = sum(1 for s in real_scores if s >= t_ai)
        fpr = real_fps / len(real_scores)
        if fpr <= max_real_fpr:
            ai_tp = sum(1 for s in ai_scores if s >= t_ai)
            recall = ai_tp / len(ai_scores)
            if recall > best_recall:
                best_recall = recall
                best_t_ai = t_ai

    best_t_real: Optional[float] = None
    best_real_specificity = -1.0
    for t_real in candidates:
        max_ai_allowed_for_real = 1.0 - t_real
        ai_fns = sum(1 for s in ai_scores if s <= max_ai_allowed_for_real)
        fnr = ai_fns / len(ai_scores)
        if fnr <= max_ai_fnr:
            real_tn = sum(1 for s in real_scores if s <= max_ai_allowed_for_real)
            spec = real_tn / len(real_scores)
            if spec > best_real_specificity:
                best_real_specificity = spec
                best_t_real = t_real

    summary = {
        "max_real_fpr_target": max_real_fpr,
        "max_ai_fnr_target": max_ai_fnr,
        "calibration_real_count": len(real_scores),
        "calibration_ai_count": len(ai_scores),
        "proposed_vision_ai_threshold": best_t_ai,
        "proposed_vision_real_threshold": best_t_real,
    }
    return best_t_ai, best_t_real, summary


def evaluate_dual_threshold_outcomes(
    y_true: Sequence[int],
    ai_scores: Sequence[float],
    *,
    ai_threshold: float,
    real_threshold: float,
) -> dict[str, Any]:
    """Measure real false-flag rate, AI catch rate, and inconclusive review rate."""
    real_total = sum(1 for y in y_true if y == 0)
    ai_total = sum(1 for y in y_true if y == 1)

    real_cleared = real_inconclusive = real_flagged_fp = 0
    ai_flagged_tp = ai_inconclusive = ai_cleared_fn = 0

    max_ai_for_real = 1.0 - real_threshold
    for y, ai_prob in zip(y_true, ai_scores):
        if ai_prob >= ai_threshold:
            if y == 1:
                ai_flagged_tp += 1
            else:
                real_flagged_fp += 1
        elif ai_prob <= max_ai_for_real:
            if y == 1:
                ai_cleared_fn += 1
            else:
                real_cleared += 1
        else:
            if y == 1:
                ai_inconclusive += 1
            else:
                real_inconclusive += 1

    total = len(y_true)
    inconclusive_total = real_inconclusive + ai_inconclusive
    return {
        "total": total,
        "real_total": real_total,
        "ai_total": ai_total,
        "real_cleared": real_cleared,
        "real_inconclusive": real_inconclusive,
        "real_flagged_fp": real_flagged_fp,
        "real_fpr_flagged": round(real_flagged_fp / real_total, 4) if real_total else None,
        "ai_flagged_tp": ai_flagged_tp,
        "ai_inconclusive": ai_inconclusive,
        "ai_cleared_fn": ai_cleared_fn,
        "ai_fnr_cleared": round(ai_cleared_fn / ai_total, 4) if ai_total else None,
        "ai_recall_flagged": round(ai_flagged_tp / ai_total, 4) if ai_total else None,
        "inconclusive_rate": round(inconclusive_total / total, 4) if total else None,
    }


def _evaluate_records(
    records: Sequence[ManifestRecord],
    classifier: AIGeneratedImageClassifier,
    *,
    max_tiles: int = 16,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for rec in records:
        report = evaluate_crop_strategies(
            rec.image_path.read_bytes(),
            classifier,
            strategies=SUPPORTED_STRATEGIES,
            max_tiles=max_tiles,
        )
        strategy_scores: dict[str, dict[str, float]] = {}
        strategy_latencies: dict[str, float] = {}
        for strat, res in report.strategies.items():
            strategy_scores[strat] = dict(res.aggregations)
            strategy_latencies[strat] = res.latency_ms

        rows.append(
            {
                "sample_id": rec.sample_id,
                "split": rec.split,
                "label": rec.label,
                "y_true": 1 if rec.label == "ai_generated" else 0,
                "source_category": rec.source_category,
                "source_group_id": rec.source_group_id,
                "scores": strategy_scores,
                "latencies_ms": strategy_latencies,
            }
        )

    split_summary: dict[str, Any] = {}
    for split_name in ("calibration", "validation", "test"):
        split_rows = [r for r in rows if r["split"] == split_name]
        if not split_rows:
            continue
        y_true = [r["y_true"] for r in split_rows]
        strat_table: dict[str, Any] = {}
        for strat in SUPPORTED_STRATEGIES:
            aggs = ("mean",) if strat == "center" else AGGREGATION_NAMES
            latencies = [r["latencies_ms"][strat] for r in split_rows]
            strat_table[strat] = {
                "mean_latency_ms": round(statistics.fmean(latencies), 2),
                "aggregations": {
                    agg: asdict(
                        compute_binary_metrics(
                            y_true,
                            [r["scores"][strat][agg] for r in split_rows],
                            cutoff=0.5,
                        )
                    )
                    for agg in aggs
                },
            }

        by_category: dict[str, Any] = {}
        for category in sorted({r["source_category"] for r in split_rows}):
            cat_rows = [r for r in split_rows if r["source_category"] == category]
            cat_y = [r["y_true"] for r in cat_rows]
            by_category[category] = asdict(
                compute_binary_metrics(
                    cat_y,
                    [r["scores"]["center"]["mean"] for r in cat_rows],
                    cutoff=0.5,
                )
            )

        split_summary[split_name] = {
            "count": len(split_rows),
            "strategies": strat_table,
            "by_source_category_center": by_category,
        }

    return {"samples": rows, "splits": split_summary}


def run_calibration_pipeline(
    manifest_path: Path,
    *,
    device: Optional[str] = None,
    max_tiles: int = 16,
    max_real_fpr: float = 0.01,
    max_ai_fnr: float = 0.05,
    classifier: Optional[AIGeneratedImageClassifier] = None,
) -> dict[str, Any]:
    """Run leakage-checked DDA crop comparison and calibration-only threshold fitting."""
    records = load_manifest(manifest_path)
    clf = classifier or AIGeneratedImageClassifier(device=device)
    if not clf.load():
        raise RuntimeError(clf._load_error or "Verified DDA checkpoint unavailable.")

    evaluated = _evaluate_records(records, clf, max_tiles=max_tiles)
    cal_rows = [r for r in evaluated["samples"] if r["split"] == "calibration"]
    threshold_report: dict[str, Any] = {"calibrated": False}

    if cal_rows:
        cal_y = [r["y_true"] for r in cal_rows]
        cal_center = [r["scores"]["center"]["mean"] for r in cal_rows]
        t_ai, t_real, cal_meta = propose_dual_thresholds(
            cal_y,
            cal_center,
            max_real_fpr=max_real_fpr,
            max_ai_fnr=max_ai_fnr,
        )
        threshold_report = dict(cal_meta)
        if t_ai is not None and t_real is not None:
            threshold_report["calibrated"] = True
            threshold_report["frozen_split_outcomes"] = {
                split_name: evaluate_dual_threshold_outcomes(
                    [r["y_true"] for r in evaluated["samples"] if r["split"] == split_name],
                    [r["scores"]["center"]["mean"] for r in evaluated["samples"] if r["split"] == split_name],
                    ai_threshold=t_ai,
                    real_threshold=t_real,
                )
                for split_name in ("calibration", "validation", "test")
                if any(r["split"] == split_name for r in evaluated["samples"])
            }

    return {
        "manifest": str(manifest_path),
        "sample_count": len(records),
        "device": clf.device,
        "model_version": clf.model_version,
        "threshold_calibration_center": threshold_report,
        "evaluation": evaluated["splits"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate and calibrate DDA on labelled manifest.")
    parser.add_argument("manifest", type=Path, help="Path to verified CSV or JSON manifest.")
    parser.add_argument("--device", choices=("auto", "cuda", "mps", "cpu"), default=None)
    parser.add_argument("--max-tiles", type=int, default=16)
    parser.add_argument("--max-real-fpr", type=float, default=0.01)
    parser.add_argument("--max-ai-fnr", type=float, default=0.05)
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    try:
        report = run_calibration_pipeline(
            args.manifest,
            device=args.device,
            max_tiles=args.max_tiles,
            max_real_fpr=args.max_real_fpr,
            max_ai_fnr=args.max_ai_fnr,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    text = json.dumps(report, indent=2)
    if args.output_json:
        args.output_json.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote calibration report to {args.output_json}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

