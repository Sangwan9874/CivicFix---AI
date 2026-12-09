"""Offline CLI to compare single-center vs multi-crop DDA predictions on local images.

Usage (from backend/):
    python -m scripts.evaluate_dda_crops /path/to/photo.jpg
    python -m scripts.evaluate_dda_crops /path/to/photo.heic --device mps --max-tiles 16 --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.vision.authenticity.ai_classifier import AIGeneratedImageClassifier
from app.vision.authenticity.evaluation import (
    SUPPORTED_STRATEGIES,
    evaluate_crop_strategies,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate DDA crop strategies offline.")
    parser.add_argument("images", nargs="+", type=Path, help="Local image file paths to evaluate.")
    parser.add_argument(
        "--device",
        choices=("auto", "cuda", "mps", "cpu"),
        default=None,
        help="Optional runtime device override.",
    )
    parser.add_argument(
        "--max-tiles",
        type=int,
        default=16,
        help="Maximum spatial tiles for the 'tiled' strategy (default: 16).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full structured JSON report including per-crop logits.",
    )
    args = parser.parse_args()

    classifier = AIGeneratedImageClassifier(device=args.device)
    if not classifier.load():
        print(f"ERROR: Could not load verified DDA model ({classifier._load_error})", file=sys.stderr)
        return 1

    reports = []
    for image_path in args.images:
        resolved = image_path.expanduser().resolve()
        if not resolved.is_file():
            print(f"ERROR: File not found: {resolved}", file=sys.stderr)
            return 1
        report = evaluate_crop_strategies(
            resolved.read_bytes(),
            classifier,
            strategies=SUPPORTED_STRATEGIES,
            max_tiles=args.max_tiles,
        )
        if args.json:
            reports.append({"file": str(resolved), **report.to_dict()})
        else:
            print(
                f"\n=== {resolved.name} ({report.image_width}x{report.image_height}, "
                f"device={report.device}) ==="
            )
            for name, res in report.strategies.items():
                print(
                    f"  {name:<10} crops={res.num_crops:<2} cov={res.coverage_ratio:<6.4f} "
                    f"mean={res.aggregations['mean']:<6.4f} median={res.aggregations['median']:<6.4f} "
                    f"max={res.aggregations['max']:<6.4f} min={res.aggregations['min']:<6.4f} "
                    f"latency={res.latency_ms:.1f}ms"
                )

    if args.json:
        print(json.dumps(reports, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

