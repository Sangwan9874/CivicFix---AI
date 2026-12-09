"""Controlled Evaluation Harness for Gemini Visual AI Image Assessment.

Evaluates whether the integrated Gemini visual assessment model (e.g. gemini-3.5-flash-lite)
reliably distinguishes AI-associated visual indicators from genuine civic photographs.

Key Properties:
- Isolated from production database and complaint workflow.
- Evaluates individual images or batch manifests.
- Ground truth is strictly supplied manually by evaluator (never inferred).
- Outputs separate CSV and JSON evaluation reports with granular telemetry and metrics.
- Enforces civic safety principles: NOT_DETECTED is never treated as proof of authenticity.

Usage:
    # Batch evaluation:
    python -m scripts.evaluate_gemini_vision --manifest evaluation/manifest.csv --output-csv evaluation/results.csv

    # Single image evaluation:
    python -m scripts.evaluate_gemini_vision --image /path/to/img.jpg --category CAMERA_REAL --sample-id sample_01
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Ensure backend root is on sys.path
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.config import gemini_vision_model
from app.vision.authenticity.gemini.client import GeminiAuthenticityClient
from app.vision.authenticity.gemini.schemas import GeminiCheckResponse, GeminiStatus

logger = logging.getLogger("gemini_evaluation")

# ---------------------------------------------------------------------------
# Supported Ground-Truth Categories
# ---------------------------------------------------------------------------

CATEGORIES_GENUINE = frozenset({
    "CAMERA_REAL",
    "WHATSAPP_COMPRESSED_REAL",
    "EDITED_REAL",
    "SCREENSHOT_REAL",
})

CATEGORIES_AI = frozenset({
    "AI_GENERATED_GEMINI",
    "AI_GENERATED_CHATGPT",
})

SUPPORTED_CATEGORIES = CATEGORIES_GENUINE | CATEGORIES_AI

# Defined Evaluation Outcomes
OUTCOME_TRUE_POSITIVE = "TRUE_POSITIVE"      # AI image correctly identified as DETECTED
OUTCOME_TRUE_NEGATIVE = "TRUE_NEGATIVE"      # Genuine image correctly assessed as NOT_DETECTED
OUTCOME_FALSE_POSITIVE = "FALSE_POSITIVE"    # Genuine image falsely assessed as DETECTED
OUTCOME_FALSE_NEGATIVE = "FALSE_NEGATIVE"    # AI image falsely assessed as NOT_DETECTED
OUTCOME_INCONCLUSIVE = "INCONCLUSIVE"        # Ambiguous / inconclusive assessment
OUTCOME_ERROR = "ERROR"                      # Provider error / unavailable / timeout


@dataclass(frozen=True)
class EvaluationRecord:
    """Individual test sample result record."""

    test_image_id: str
    image_path: str
    image_sha256: str
    ground_truth_category: str
    ground_truth_is_ai: bool
    gemini_status: str
    gemini_explanation: str
    model_identifier: str
    error_code: Optional[str]
    latency_seconds: float
    matches_criterion: bool
    outcome_type: str
    evaluated_at: str


@dataclass(frozen=True)
class CategoryMetrics:
    """Performance metrics aggregated for a specific ground-truth category."""

    category: str
    total_count: int
    is_ai_category: bool
    matches_criterion_count: int
    criterion_match_rate: float
    detected_count: int
    not_detected_count: int
    inconclusive_count: int
    error_count: int
    avg_latency_seconds: float


@dataclass(frozen=True)
class EvaluationSummaryMetrics:
    """Aggregate metrics across the entire evaluated dataset."""

    total_samples: int
    total_genuine: int
    total_ai: int
    ai_detection_rate: float            # Recall on AI images: TP / (Total AI)
    false_positive_rate: float          # FPR on Genuine images: FP / (Total Genuine)
    false_negative_rate: float          # FNR on AI images: FN / (Total AI)
    inconclusive_rate_total: float      # Overall inconclusive rate: Inconclusive / Total
    inconclusive_rate_genuine: float    # Inconclusive on genuine images
    inconclusive_rate_ai: float         # Inconclusive on AI images
    error_rate: float                   # Provider error rate: Errors / Total
    overall_criterion_match_rate: float # Correctly assessed (TP + TN) / Total
    mean_latency_seconds: float
    per_category: Dict[str, CategoryMetrics]


# ---------------------------------------------------------------------------
# Utility Functions
# ---------------------------------------------------------------------------

def calculate_sha256(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def evaluate_single_sample(
    client: GeminiAuthenticityClient,
    image_bytes: bytes,
    sample_id: str,
    image_path: str,
    category: str,
) -> EvaluationRecord:
    """Evaluate a single image using the Gemini client and compare against ground truth."""
    if category not in SUPPORTED_CATEGORIES:
        raise ValueError(
            f"Unsupported category '{category}'. Must be one of: {sorted(SUPPORTED_CATEGORIES)}"
        )

    is_ai = category in CATEGORIES_AI
    image_sha = calculate_sha256(image_bytes)
    now_iso = datetime.now(timezone.utc).isoformat()

    start_time = time.perf_counter()
    check_response: GeminiCheckResponse = client.assess_image_bytes(image_bytes)
    latency = time.perf_counter() - start_time

    status_str = check_response.status.value
    explanation_str = check_response.explanation or ""
    error_code = check_response.error_code

    # Determine evaluation outcome and criterion match
    if check_response.status in {GeminiStatus.ERROR, GeminiStatus.UNAVAILABLE, GeminiStatus.NOT_CONFIGURED}:
        outcome_type = OUTCOME_ERROR
        matches = False
    elif check_response.status == GeminiStatus.INCONCLUSIVE:
        outcome_type = OUTCOME_INCONCLUSIVE
        matches = False
    elif is_ai:
        if check_response.status == GeminiStatus.DETECTED:
            outcome_type = OUTCOME_TRUE_POSITIVE
            matches = True
        else:  # NOT_DETECTED on an AI image
            outcome_type = OUTCOME_FALSE_NEGATIVE
            matches = False
    else:  # Genuine image
        if check_response.status == GeminiStatus.NOT_DETECTED:
            outcome_type = OUTCOME_TRUE_NEGATIVE
            matches = True
        else:  # DETECTED on a genuine image
            outcome_type = OUTCOME_FALSE_POSITIVE
            matches = False

    return EvaluationRecord(
        test_image_id=sample_id,
        image_path=image_path,
        image_sha256=image_sha,
        ground_truth_category=category,
        ground_truth_is_ai=is_ai,
        gemini_status=status_str,
        gemini_explanation=explanation_str,
        model_identifier=check_response.model or client.model_name,
        error_code=error_code,
        latency_seconds=round(latency, 4),
        matches_criterion=matches,
        outcome_type=outcome_type,
        evaluated_at=now_iso,
    )


def compute_metrics(records: Sequence[EvaluationRecord]) -> EvaluationSummaryMetrics:
    """Compute aggregate statistical metrics across all evaluated records."""
    total = len(records)
    if total == 0:
        raise ValueError("Cannot compute metrics on an empty record set.")

    by_category: Dict[str, List[EvaluationRecord]] = {c: [] for c in SUPPORTED_CATEGORIES}
    for rec in records:
        if rec.ground_truth_category in by_category:
            by_category[rec.ground_truth_category].append(rec)

    total_ai = sum(1 for r in records if r.ground_truth_is_ai)
    total_genuine = total - total_ai

    tp = sum(1 for r in records if r.outcome_type == OUTCOME_TRUE_POSITIVE)
    tn = sum(1 for r in records if r.outcome_type == OUTCOME_TRUE_NEGATIVE)
    fp = sum(1 for r in records if r.outcome_type == OUTCOME_FALSE_POSITIVE)
    fn = sum(1 for r in records if r.outcome_type == OUTCOME_FALSE_NEGATIVE)
    inc_total = sum(1 for r in records if r.outcome_type == OUTCOME_INCONCLUSIVE)
    inc_genuine = sum(1 for r in records if not r.ground_truth_is_ai and r.outcome_type == OUTCOME_INCONCLUSIVE)
    inc_ai = sum(1 for r in records if r.ground_truth_is_ai and r.outcome_type == OUTCOME_INCONCLUSIVE)
    err_total = sum(1 for r in records if r.outcome_type == OUTCOME_ERROR)

    ai_detection_rate = (tp / total_ai) if total_ai > 0 else 0.0
    false_positive_rate = (fp / total_genuine) if total_genuine > 0 else 0.0
    false_negative_rate = (fn / total_ai) if total_ai > 0 else 0.0
    inconclusive_rate_total = inc_total / total
    inconclusive_rate_genuine = (inc_genuine / total_genuine) if total_genuine > 0 else 0.0
    inconclusive_rate_ai = (inc_ai / total_ai) if total_ai > 0 else 0.0
    error_rate = err_total / total
    overall_match_rate = (tp + tn) / total
    mean_latency = sum(r.latency_seconds for r in records) / total

    cat_metrics: Dict[str, CategoryMetrics] = {}
    for cat, recs in by_category.items():
        count = len(recs)
        is_ai = cat in CATEGORIES_AI
        if count == 0:
            cat_metrics[cat] = CategoryMetrics(
                category=cat,
                total_count=0,
                is_ai_category=is_ai,
                matches_criterion_count=0,
                criterion_match_rate=0.0,
                detected_count=0,
                not_detected_count=0,
                inconclusive_count=0,
                error_count=0,
                avg_latency_seconds=0.0,
            )
            continue

        matches_count = sum(1 for r in recs if r.matches_criterion)
        cat_metrics[cat] = CategoryMetrics(
            category=cat,
            total_count=count,
            is_ai_category=is_ai,
            matches_criterion_count=matches_count,
            criterion_match_rate=round(matches_count / count, 4),
            detected_count=sum(1 for r in recs if r.gemini_status == "DETECTED"),
            not_detected_count=sum(1 for r in recs if r.gemini_status == "NOT_DETECTED"),
            inconclusive_count=sum(1 for r in recs if r.gemini_status == "INCONCLUSIVE"),
            error_count=sum(1 for r in recs if r.gemini_status in {"ERROR", "UNAVAILABLE", "NOT_CONFIGURED"}),
            avg_latency_seconds=round(sum(r.latency_seconds for r in recs) / count, 4),
        )

    return EvaluationSummaryMetrics(
        total_samples=total,
        total_genuine=total_genuine,
        total_ai=total_ai,
        ai_detection_rate=round(ai_detection_rate, 4),
        false_positive_rate=round(false_positive_rate, 4),
        false_negative_rate=round(false_negative_rate, 4),
        inconclusive_rate_total=round(inconclusive_rate_total, 4),
        inconclusive_rate_genuine=round(inconclusive_rate_genuine, 4),
        inconclusive_rate_ai=round(inconclusive_rate_ai, 4),
        error_rate=round(error_rate, 4),
        overall_criterion_match_rate=round(overall_match_rate, 4),
        mean_latency_seconds=round(mean_latency, 4),
        per_category=cat_metrics,
    )


# ---------------------------------------------------------------------------
# Output Formatters
# ---------------------------------------------------------------------------

def write_results_csv(records: Sequence[EvaluationRecord], output_path: Path) -> None:
    """Save individual evaluation test results to CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "test_image_id",
        "ground_truth_category",
        "ground_truth_is_ai",
        "gemini_status",
        "matches_criterion",
        "outcome_type",
        "latency_seconds",
        "error_code",
        "model_identifier",
        "image_sha256",
        "image_path",
        "gemini_explanation",
        "evaluated_at",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(asdict(r))


def write_summary_json(
    metrics: EvaluationSummaryMetrics,
    records: Sequence[EvaluationRecord],
    output_path: Path,
) -> None:
    """Save complete evaluation summary and records to JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "summary": {
            "total_samples": metrics.total_samples,
            "total_genuine": metrics.total_genuine,
            "total_ai": metrics.total_ai,
            "ai_detection_rate": metrics.ai_detection_rate,
            "false_positive_rate": metrics.false_positive_rate,
            "false_negative_rate": metrics.false_negative_rate,
            "inconclusive_rate_total": metrics.inconclusive_rate_total,
            "inconclusive_rate_genuine": metrics.inconclusive_rate_genuine,
            "inconclusive_rate_ai": metrics.inconclusive_rate_ai,
            "error_rate": metrics.error_rate,
            "overall_criterion_match_rate": metrics.overall_criterion_match_rate,
            "mean_latency_seconds": metrics.mean_latency_seconds,
            "per_category": {cat: asdict(m) for cat, m in metrics.per_category.items()},
        },
        "records": [asdict(r) for r in records],
    }
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def generate_markdown_report(
    metrics: EvaluationSummaryMetrics,
    records: Sequence[EvaluationRecord],
    model_name: str,
) -> str:
    """Generate a clean markdown report of the evaluation findings."""
    lines: List[str] = []
    lines.append("# CivicFix — Gemini Visual Assessment Layer Evaluation Report")
    lines.append("")
    lines.append(f"**Date:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}  ")
    lines.append(f"**Evaluated Model:** `{model_name}`  ")
    lines.append(f"**Sample Size (N):** {metrics.total_samples} images ({metrics.total_genuine} Genuine, {metrics.total_ai} AI-Generated)  ")
    lines.append("**Assessment Layer:** Layer 3 Independent Visual AI Assessment (Advisory only)  ")
    lines.append("")
    lines.append("> [!IMPORTANT]")
    lines.append("> **Civic Safety Principle:** `NOT_DETECTED` means Gemini did not observe sufficient AI-associated visual indicators. It MUST NOT be interpreted as proof that an image is genuine or camera-original.")
    lines.append("")
    lines.append("## 1. Key Performance Metrics")
    lines.append("")
    lines.append("| Metric | Measured Value | Target / Ideal | Evaluation Interpretation |")
    lines.append("| :--- | :---: | :---: | :--- |")
    lines.append(f"| **AI Detection Rate (Recall)** | **{metrics.ai_detection_rate * 100:.1f}%** | High (>80%) | Rate at which synthetic civic images are flagged as `DETECTED` |")
    lines.append(f"| **False-Positive Rate (Genuine)** | **{metrics.false_positive_rate * 100:.1f}%** | Low (<5%) | Genuine civic photos incorrectly flagged as `DETECTED` |")
    lines.append(f"| **False-Negative Rate (AI)** | **{metrics.false_negative_rate * 100:.1f}%** | Low (<20%) | Synthetic civic images missed as `NOT_DETECTED` |")
    lines.append(f"| **Inconclusive Rate (Total)** | **{metrics.inconclusive_rate_total * 100:.1f}%** | Moderate | Ambiguous or low-confidence visual assessments |")
    lines.append(f"| **Error / Unavailable Rate** | **{metrics.error_rate * 100:.1f}%** | 0% | Upstream timeouts, rate-limits, or API errors |")
    lines.append(f"| **Overall Criterion Match Rate** | **{metrics.overall_criterion_match_rate * 100:.1f}%** | High | Fraction of samples meeting intended category criterion |")
    lines.append(f"| **Mean API Latency** | **{metrics.mean_latency_seconds:.2f}s** | <5.0s | End-to-end evaluation latency per image |")
    lines.append("")
    lines.append("## 2. Category-by-Category Breakdown")
    lines.append("")
    lines.append("| Category | Class | Total | Criterion Met | DETECTED | NOT DETECTED | INCONCLUSIVE | ERROR | Avg Latency |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")

    for cat_name in sorted(SUPPORTED_CATEGORIES):
        m = metrics.per_category.get(cat_name)
        if not m or m.total_count == 0:
            lines.append(f"| `{cat_name}` | — | 0 | — | — | — | — | — | — |")
            continue
        cls_label = "AI" if m.is_ai_category else "Genuine"
        match_pct = f"{m.criterion_match_rate * 100:.1f}%"
        lines.append(
            f"| `{cat_name}` | {cls_label} | {m.total_count} | {m.matches_criterion_count} ({match_pct}) | "
            f"{m.detected_count} | {m.not_detected_count} | {m.inconclusive_count} | {m.error_count} | {m.avg_latency_seconds:.2f}s |"
        )

    lines.append("")
    lines.append("## 3. Granular Test Results")
    lines.append("")
    lines.append("| Sample ID | Category | Status | Outcome | Latency | Explanation Summary |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :--- |")
    for r in records:
        short_exp = (r.gemini_explanation[:80] + "...") if len(r.gemini_explanation) > 80 else r.gemini_explanation
        short_exp = short_exp.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{r.test_image_id}` | `{r.ground_truth_category}` | **{r.gemini_status}** | `{r.outcome_type}` | {r.latency_seconds:.2f}s | {short_exp} |"
        )

    lines.append("")
    lines.append("## 4. Inherent Limitations of General-Purpose Multimodal Models for AI-Image Detection")
    lines.append("")
    lines.append("1. **Visual Semantics vs. Pixel-Level Artifacts**: Multimodal LLMs evaluate high-level scene semantics, textures, and geometry. They lack low-level pixel spectral/frequency domain analyzers (e.g., FFT, DCT, or DINO patch residuals) needed to detect subtle diffusion artifacts that look semantically plausible.")
    lines.append("2. **Vulnerability to Lossy Compression**: When genuine civic images undergo WhatsApp recompression or resizing, block compression artifacts can occasionally trigger false suspicion, or conversely, mask subtle AI artifacts.")
    lines.append("3. **Absence of Calibrated Probability**: Outputs from prompt-based classifications are categorical heuristic judgements, not mathematically calibrated posterior probabilities. They cannot serve as independent proof.")
    lines.append("4. **Necessity of Evidence Fusion**: Gemini visual assessment must strictly remain an advisory signal alongside cryptographic provenance (OpenAI C2PA/SynthID) and visual feature classifiers (DDA). Gemini results must never independently confirm or reject a citizen complaint.")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI Workflow
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Controlled evaluation harness for CivicFix Gemini Visual AI Assessment."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--manifest",
        type=Path,
        help="Path to CSV or JSON evaluation manifest file.",
    )
    group.add_argument(
        "--image",
        type=Path,
        help="Path to a single test image file.",
    )

    parser.add_argument(
        "--category",
        type=str,
        choices=sorted(SUPPORTED_CATEGORIES),
        help="Ground-truth category (required when using --image).",
    )
    parser.add_argument(
        "--sample-id",
        type=str,
        default=None,
        help="Optional identifier for single image evaluation.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("evaluation_results_gemini.csv"),
        help="Path to output CSV file (default: evaluation_results_gemini.csv).",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("evaluation_results_gemini.json"),
        help="Path to output JSON summary file (default: evaluation_results_gemini.json).",
    )
    parser.add_argument(
        "--report-md",
        type=Path,
        default=None,
        help="Optional path to output markdown report file.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Model identifier override (defaults to configured GEMINI_VISION_MODEL).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Delay in seconds between requests in batch mode (default: 0.5s).",
    )
    return parser.parse_args()


def load_manifest_records(manifest_path: Path) -> List[Tuple[str, Path, str]]:
    """Parse CSV or JSON manifest returning (sample_id, image_path, category)."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    items: List[Tuple[str, Path, str]] = []
    base_dir = manifest_path.parent

    if manifest_path.suffix.lower() == ".csv":
        with manifest_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Skip comments or empty rows
                sid = (row.get("sample_id") or row.get("test_image_id") or "").strip()
                if not sid or sid.startswith("#"):
                    continue
                raw_path = (row.get("image_path") or row.get("path") or "").strip()
                cat = (row.get("ground_truth_category") or row.get("category") or "").strip()

                img_p = Path(raw_path)
                if not img_p.is_absolute():
                    img_p = (base_dir / img_p).resolve()

                if cat not in SUPPORTED_CATEGORIES:
                    raise ValueError(f"Sample '{sid}' has invalid category '{cat}'")

                items.append((sid, img_p, cat))

    elif manifest_path.suffix.lower() == ".json":
        with manifest_path.open("r", encoding="utf-8") as f:
            raw_data = json.load(f)
            rows = raw_data if isinstance(raw_data, list) else raw_data.get("samples", [])
            for row in rows:
                sid = str(row.get("sample_id") or row.get("test_image_id") or "").strip()
                raw_path = str(row.get("image_path") or row.get("path") or "").strip()
                cat = str(row.get("ground_truth_category") or row.get("category") or "").strip()
                img_p = Path(raw_path)
                if not img_p.is_absolute():
                    img_p = (base_dir / img_p).resolve()
                if cat not in SUPPORTED_CATEGORIES:
                    raise ValueError(f"Sample '{sid}' has invalid category '{cat}'")
                items.append((sid, img_p, cat))
    else:
        raise ValueError("Manifest must be .csv or .json")

    return items


def main() -> int:
    args = parse_args()

    # 1. Initialize Client
    target_model = args.model or gemini_vision_model()
    client = GeminiAuthenticityClient(model=target_model)
    print(f"\n=======================================================")
    print(f"CivicFix — Gemini Visual Assessment Evaluation Harness")
    print(f"Model: {client.model_name}")
    print(f"Configured: {client.is_configured}")
    print(f"=======================================================\n")

    if not client.is_configured:
        print("ERROR: GEMINI_API_KEY is not configured in backend configuration.")
        return 1

    # 2. Collect items to evaluate
    items_to_eval: List[Tuple[str, Path, str]] = []

    if args.image:
        if not args.category:
            print("ERROR: --category is required when specifying --image.")
            return 1
        img_p = args.image.resolve()
        sid = args.sample_id or img_p.stem
        items_to_eval.append((sid, img_p, args.category))
    else:
        try:
            items_to_eval = load_manifest_records(args.manifest)
        except Exception as exc:
            print(f"ERROR loading manifest: {exc}")
            return 1

    print(f"Collected {len(items_to_eval)} test samples across {len(SUPPORTED_CATEGORIES)} categories.\n")

    # 3. Execute evaluation
    results: List[EvaluationRecord] = []
    for idx, (sid, img_p, cat) in enumerate(items_to_eval, 1):
        if not img_p.is_file():
            print(f"[{idx}/{len(items_to_eval)}] WARNING: Image file not found: {img_p} — skipping")
            continue

        try:
            image_bytes = img_p.read_bytes()
        except Exception as exc:
            print(f"[{idx}/{len(items_to_eval)}] ERROR reading {img_p}: {exc} — skipping")
            continue

        print(f"[{idx}/{len(items_to_eval)}] Evaluating: {sid} ({cat})...", end="", flush=True)
        rec = evaluate_single_sample(client, image_bytes, sid, str(img_p), cat)
        results.append(rec)
        print(f" -> {rec.gemini_status} [{rec.outcome_type}] ({rec.latency_seconds:.2f}s)")

        if args.delay > 0 and idx < len(items_to_eval):
            time.sleep(args.delay)

    if not results:
        print("ERROR: No valid evaluation records were processed.")
        return 1

    # 4. Compute Metrics
    metrics = compute_metrics(results)

    # 5. Output Results
    write_results_csv(results, args.output_csv)
    print(f"\nSaved CSV results to: {args.output_csv.resolve()}")

    if args.output_json:
        write_summary_json(metrics, results, args.output_json)
        print(f"Saved JSON metrics to: {args.output_json.resolve()}")

    if args.report_md:
        md_text = generate_markdown_report(metrics, results, client.model_name)
        args.report_md.parent.mkdir(parents=True, exist_ok=True)
        args.report_md.write_text(md_text, encoding="utf-8")
        print(f"Saved Markdown report to: {args.report_md.resolve()}")

    # 6. Print Summary Tables
    print("\n-------------------------------------------------------")
    print(f"EVALUATION SUMMARY (Sample Size N={metrics.total_samples})")
    print("-------------------------------------------------------")
    print(f"AI Detection Rate (Recall):        {metrics.ai_detection_rate * 100:.1f}%")
    print(f"False-Positive Rate on Genuine:    {metrics.false_positive_rate * 100:.1f}%")
    print(f"False-Negative Rate on AI:         {metrics.false_negative_rate * 100:.1f}%")
    print(f"Inconclusive Rate (Total):         {metrics.inconclusive_rate_total * 100:.1f}%")
    print(f"Error / Unavailable Rate:          {metrics.error_rate * 100:.1f}%")
    print(f"Overall Criterion Match Rate:      {metrics.overall_criterion_match_rate * 100:.1f}%")
    print(f"Mean Latency:                      {metrics.mean_latency_seconds:.2f}s")
    print("-------------------------------------------------------\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())

