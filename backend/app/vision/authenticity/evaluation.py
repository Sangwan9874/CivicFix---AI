"""Controlled offline multi-crop evaluation utilities for DDA.

Compares official single center-crop inference against 5-crop and tiled-crop
strategies on authentic and synthetic images without changing production
`POST /api/v1/vision/authenticity-check` behavior. Reuses a single loaded
`AIGeneratedImageClassifier` instance.
"""

from __future__ import annotations

import math
import statistics
import time
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Optional, Sequence, Tuple

from PIL import Image

from app.vision.authenticity.ai_classifier import AIGeneratedImageClassifier
from app.vision.authenticity.preprocessing import (
    DDA_INPUT_SIZE,
    decode_image_to_rgb,
    preprocess_pil_for_dda,
)

SUPPORTED_STRATEGIES = ("center", "five_crop", "tiled")


@dataclass(frozen=True)
class CropRegion:
    """Named crop PIL image together with its pixel bounding box in original space."""

    name: str
    image: Image.Image
    box: Tuple[int, int, int, int]


@dataclass(frozen=True)
class CropPrediction:
    """Single-crop DDA logit and probability prediction."""

    name: str
    logit: float
    ai_probability: float
    real_probability: float


@dataclass(frozen=True)
class CropStrategyResult:
    """Aggregated evaluation result for one cropping strategy."""

    strategy: str
    num_crops: int
    coverage_ratio: float
    crops: list[CropPrediction]
    aggregations: dict[str, float]
    latency_ms: float


@dataclass(frozen=True)
class MultiCropEvaluationReport:
    """Comparison across crop strategies on one image."""

    image_width: int
    image_height: int
    device: str
    model_version: str
    strategies: dict[str, CropStrategyResult]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _pad_to_min_size(image: Image.Image, min_size: int) -> Tuple[Image.Image, int, int]:
    """Center-pad RGB image with black borders when smaller than `min_size`."""
    width, height = image.size
    if width >= min_size and height >= min_size:
        return image, 0, 0

    target_w = max(width, min_size)
    target_h = max(height, min_size)
    offset_x = (target_w - width) // 2
    offset_y = (target_h - height) // 2
    canvas = Image.new("RGB", (target_w, target_h), (0, 0, 0))
    canvas.paste(image, (offset_x, offset_y))
    return canvas, offset_x, offset_y


def _clip_box_to_original(
    box: Tuple[int, int, int, int],
    offset_x: int,
    offset_y: int,
    orig_w: int,
    orig_h: int,
) -> Tuple[int, int, int, int]:
    left = max(0, min(orig_w, box[0] - offset_x))
    top = max(0, min(orig_h, box[1] - offset_y))
    right = max(left, min(orig_w, box[2] - offset_x))
    bottom = max(top, min(orig_h, box[3] - offset_y))
    return (left, top, right, bottom)


def compute_union_coverage_ratio(
    boxes: Iterable[Tuple[int, int, int, int]],
    orig_w: int,
    orig_h: int,
) -> float:
    """Compute exact union area ratio of clipped crop boxes over original pixels."""
    total_area = max(1, orig_w * orig_h)
    norm_boxes = [b for b in boxes if b[2] > b[0] and b[3] > b[1]]
    if not norm_boxes:
        return 0.0

    xs = sorted({b[0] for b in norm_boxes} | {b[2] for b in norm_boxes})
    covered = 0
    for idx in range(len(xs) - 1):
        x0, x1 = xs[idx], xs[idx + 1]
        if x1 <= x0:
            continue
        intervals = sorted((b[1], b[3]) for b in norm_boxes if b[0] <= x0 and b[2] >= x1)
        if not intervals:
            continue
        merged_h = 0
        cur_start, cur_end = intervals[0]
        for start, end in intervals[1:]:
            if start <= cur_end:
                cur_end = max(cur_end, end)
            else:
                merged_h += cur_end - cur_start
                cur_start, cur_end = start, end
        merged_h += cur_end - cur_start
        covered += (x1 - x0) * merged_h

    return round(min(1.0, covered / total_area), 4)


def extract_center_crop(
    image: Image.Image,
    crop_size: int = DDA_INPUT_SIZE,
) -> list[CropRegion]:
    """Extract the official single `336x336` center crop."""
    orig_w, orig_h = image.size
    padded, ox, oy = _pad_to_min_size(image, crop_size)
    pw, ph = padded.size
    left = (pw - crop_size) // 2
    top = (ph - crop_size) // 2
    box = (left, top, left + crop_size, top + crop_size)
    return [
        CropRegion(
            name="center",
            image=padded.crop(box),
            box=_clip_box_to_original(box, ox, oy, orig_w, orig_h),
        )
    ]


def extract_five_crops(
    image: Image.Image,
    crop_size: int = DDA_INPUT_SIZE,
) -> list[CropRegion]:
    """Extract center plus 4 corner `336x336` crops."""
    orig_w, orig_h = image.size
    padded, ox, oy = _pad_to_min_size(image, crop_size)
    pw, ph = padded.size
    cx = (pw - crop_size) // 2
    cy = (ph - crop_size) // 2
    specs = (
        ("center", (cx, cy, cx + crop_size, cy + crop_size)),
        ("top_left", (0, 0, crop_size, crop_size)),
        ("top_right", (pw - crop_size, 0, pw, crop_size)),
        ("bottom_left", (0, ph - crop_size, crop_size, ph)),
        ("bottom_right", (pw - crop_size, ph - crop_size, pw, ph)),
    )
    return [
        CropRegion(
            name=name,
            image=padded.crop(box),
            box=_clip_box_to_original(box, ox, oy, orig_w, orig_h),
        )
        for name, box in specs
    ]


def _axis_positions(length: int, crop_size: int, stride: int) -> list[int]:
    if length <= crop_size:
        return [0]
    positions = list(range(0, length - crop_size + 1, stride))
    last = length - crop_size
    if positions[-1] != last:
        positions.append(last)
    return positions


def _evenly_sampled_positions(length: int, crop_size: int, count: int) -> list[int]:
    if count <= 1 or length <= crop_size:
        return [(length - crop_size) // 2] if length > crop_size else [0]
    span = length - crop_size
    raw = [round(i * span / (count - 1)) for i in range(count)]
    deduped = list(dict.fromkeys(raw))
    return deduped


def extract_tiled_crops(
    image: Image.Image,
    crop_size: int = DDA_INPUT_SIZE,
    *,
    stride: Optional[int] = None,
    max_tiles: Optional[int] = 16,
) -> list[CropRegion]:
    """Extract edge-to-edge spatial `336x336` tiles, subsampling grid when capped."""
    orig_w, orig_h = image.size
    padded, ox, oy = _pad_to_min_size(image, crop_size)
    pw, ph = padded.size
    step = stride or crop_size
    if step <= 0:
        raise ValueError("stride must be positive")

    xs = _axis_positions(pw, crop_size, step)
    ys = _axis_positions(ph, crop_size, step)

    if max_tiles is not None and len(xs) * len(ys) > max_tiles:
        if max_tiles <= 0:
            raise ValueError("max_tiles must be positive when set")
        aspect = pw / max(1, ph)
        ny = max(1, min(len(ys), round(math.sqrt(max_tiles / max(aspect, 0.25)))))
        nx = max(1, min(len(xs), max_tiles // ny))
        while nx * ny > max_tiles and (nx > 1 or ny > 1):
            if nx >= ny and nx > 1:
                nx -= 1
            elif ny > 1:
                ny -= 1
        xs = _evenly_sampled_positions(pw, crop_size, nx)
        ys = _evenly_sampled_positions(ph, crop_size, ny)

    regions: list[CropRegion] = []
    for row_idx, top in enumerate(ys):
        for col_idx, left in enumerate(xs):
            box = (left, top, left + crop_size, top + crop_size)
            regions.append(
                CropRegion(
                    name=f"tile_r{row_idx}_c{col_idx}",
                    image=padded.crop(box),
                    box=_clip_box_to_original(box, ox, oy, orig_w, orig_h),
                )
            )
    return regions


def aggregate_crop_probabilities(ai_probs: Sequence[float]) -> dict[str, float]:
    """Aggregate per-crop AI probabilities using summary statistics."""
    if not ai_probs:
        raise ValueError("Cannot aggregate empty crop probability sequence.")
    return {
        "mean": round(statistics.fmean(ai_probs), 4),
        "median": round(float(statistics.median(ai_probs)), 4),
        "max": round(max(ai_probs), 4),
        "min": round(min(ai_probs), 4),
    }


def _evaluate_regions(
    strategy: str,
    regions: Sequence[CropRegion],
    orig_w: int,
    orig_h: int,
    classifier: AIGeneratedImageClassifier,
    batch_size: int = 8,
) -> CropStrategyResult:
    import torch

    start = time.perf_counter()
    tensors = [preprocess_pil_for_dda(region.image) for region in regions]
    logits: list[float] = []
    for offset in range(0, len(tensors), batch_size):
        chunk = torch.stack(tensors[offset : offset + batch_size], dim=0)
        logits.extend(classifier.predict_tensor_batch(chunk))

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    crops: list[CropPrediction] = []
    for region, logit in zip(regions, logits):
        ai_prob, real_prob = classifier.logit_to_probabilities(logit)
        crops.append(
            CropPrediction(
                name=region.name,
                logit=round(logit, 4),
                ai_probability=ai_prob,
                real_probability=real_prob,
            )
        )

    aggregations = aggregate_crop_probabilities([c.ai_probability for c in crops])
    coverage = compute_union_coverage_ratio([r.box for r in regions], orig_w, orig_h)
    return CropStrategyResult(
        strategy=strategy,
        num_crops=len(crops),
        coverage_ratio=coverage,
        crops=crops,
        aggregations=aggregations,
        latency_ms=elapsed_ms,
    )


def evaluate_crop_strategies(
    image_bytes: bytes,
    classifier: AIGeneratedImageClassifier,
    *,
    strategies: Tuple[str, ...] = SUPPORTED_STRATEGIES,
    crop_size: int = DDA_INPUT_SIZE,
    max_tiles: Optional[int] = 16,
    batch_size: int = 8,
) -> MultiCropEvaluationReport:
    """Evaluate multiple crop strategies on raw image bytes using one loaded model."""
    for strategy in strategies:
        if strategy not in SUPPORTED_STRATEGIES:
            raise ValueError(
                f"Unsupported crop strategy {strategy!r}; choose from {SUPPORTED_STRATEGIES}."
            )

    if not classifier.load():
        raise RuntimeError(classifier._load_error or "Verified DDA model is unavailable.")

    rgb_image = decode_image_to_rgb(image_bytes)
    orig_w, orig_h = rgb_image.size

    results: dict[str, CropStrategyResult] = {}
    for strategy in strategies:
        if strategy == "center":
            regions = extract_center_crop(rgb_image, crop_size=crop_size)
        elif strategy == "five_crop":
            regions = extract_five_crops(rgb_image, crop_size=crop_size)
        else:
            regions = extract_tiled_crops(rgb_image, crop_size=crop_size, max_tiles=max_tiles)

        results[strategy] = _evaluate_regions(
            strategy=strategy,
            regions=regions,
            orig_w=orig_w,
            orig_h=orig_h,
            classifier=classifier,
            batch_size=batch_size,
        )

    return MultiCropEvaluationReport(
        image_width=orig_w,
        image_height=orig_h,
        device=classifier.device or "unknown",
        model_version=classifier.model_version,
        strategies=results,
    )

