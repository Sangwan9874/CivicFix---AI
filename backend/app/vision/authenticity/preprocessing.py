"""Image validation, orientation correction, format compatibility, and DDA preprocessing.

Handles citizen photo uploads safely prior to inference without stripping EXIF
metadata from the original bytes, and exposes the verified official DDA tensor
preprocessing pipeline (`CenterCrop(336)` + CLIP normalization) for Part 4.
"""

import io
import logging
import threading
from typing import Tuple

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import vision_max_pixels, vision_max_upload_bytes
from app.errors import ApiError

logger = logging.getLogger(__name__)

# Allowed container formats for citizen authenticity checks.
ALLOWED_AUTHENTICITY_FORMATS = frozenset({"JPEG", "PNG", "WEBP", "HEIF"})

# ISOBMFF `ftyp` major/compatible brands representing HEIC/HEIF still images.
# AVIF (`avif` / `avis`) is intentionally excluded even when `mif1` appears as
# a compatible brand.
HEIC_HEIF_BRANDS = frozenset(
    {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"heis", b"hevm", b"hevs"}
)
AVIF_BRANDS = frozenset({b"avif", b"avis"})

# Solid white background used when compositing images with transparency.
TRANSPARENT_COMPOSITE_BG = (255, 255, 255, 255)

# Official Dual Data Alignment (DDA) preprocessing specification verified from
# `roy-ch/Dual-Data-Alignment` (`Inference/inference.py`).
DDA_INPUT_SIZE = 336
DDA_CLIP_MEAN = (0.48145466, 0.4578275, 0.40821073)
DDA_CLIP_STD = (0.26862954, 0.26130258, 0.27577711)

_heif_lock = threading.Lock()
_heif_registered = False


def ensure_heif_registered() -> bool:
    """Register the `pillow-heif` opener with Pillow once, thread-safely."""
    global _heif_registered
    if _heif_registered:
        return True
    with _heif_lock:
        if _heif_registered:
            return True
        try:
            import pillow_heif

            pillow_heif.register_heif_opener()
            _heif_registered = True
            return True
        except ImportError:
            logger.warning("pillow-heif is not installed; HEIC/HEIF decoding is unavailable.")
            return False


def sniff_image_format(data: bytes) -> str | None:
    """Detect actual image format from header magic bytes rather than filename or MIME.

    Returns one of `'JPEG'`, `'PNG'`, `'WEBP'`, `'HEIF'`, or `None` if unsupported.
    """
    if len(data) < 3:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        box_size = int.from_bytes(data[0:4], "big")
        box_end = len(data) if box_size == 0 else min(len(data), max(12, box_size))
        major_brand = data[8:12]
        if major_brand in AVIF_BRANDS:
            return None
        compatible_brands = [
            data[i : i + 4] for i in range(16, box_end - ((box_end - 16) % 4), 4)
        ]
        if major_brand in HEIC_HEIF_BRANDS or any(
            brand in HEIC_HEIF_BRANDS for brand in compatible_brands
        ):
            return "HEIF"
    return None


def normalize_orientation_and_rgb(image: Image.Image) -> Image.Image:
    """Apply EXIF orientation correction, composite transparency, and convert to RGB.

    Order is deliberate:
    1. `ImageOps.exif_transpose()` rotates/flips pixel data upright before any crop.
       If EXIF metadata itself is malformed and cannot be parsed/transposed on an
       otherwise valid decoded image, log a warning and keep the decoded pixels.
    2. Transparent regions (`RGBA`, `LA`, `PA`, or `transparency` metadata such as
       palette-based PNGs with `tRNS`) are composited over a consistent solid
       white background so hidden transparent RGB values never leak into inference.
    3. Remaining modes (`L`, `1`, `CMYK`, `YCbCr`, etc.) are converted cleanly to `RGB`.
    """
    try:
        transposed = ImageOps.exif_transpose(image)
    except Exception as exc:
        logger.warning(
            "EXIF orientation transpose failed for %s (%sx%s, mode=%s); proceeding without EXIF rotation: %s: %s",
            image.format,
            image.width,
            image.height,
            image.mode,
            type(exc).__name__,
            exc,
        )
        transposed = image

    has_alpha = transposed.mode in ("RGBA", "LA", "PA") or "transparency" in transposed.info
    if has_alpha:
        rgba = transposed.convert("RGBA")
        background = Image.new("RGBA", rgba.size, TRANSPARENT_COMPOSITE_BG)
        return Image.alpha_composite(background, rgba).convert("RGB")

    if transposed.mode != "RGB":
        return transposed.convert("RGB")
    return transposed


def validate_and_decode_image(
    data: bytes,
    *,
    max_bytes: int | None = None,
    max_pixels: int | None = None,
    allowed_formats: frozenset[str] = ALLOWED_AUTHENTICITY_FORMATS,
) -> Tuple[Image.Image, str]:
    """Validate raw upload bytes and decode into an upright RGB PIL image.

    Inspects actual file bytes, enforces size and decompression-bomb protections,
    preserves orientation via EXIF transposition, and handles alpha/CMYK/grayscale
    modes without mutating the caller's original byte buffer.
    """
    size_limit = vision_max_upload_bytes() if max_bytes is None else max_bytes
    pixel_limit = vision_max_pixels() if max_pixels is None else max_pixels

    if len(data) > size_limit:
        limit_mb = round(size_limit / (1024 * 1024), 1)
        limit_label = int(limit_mb) if limit_mb.is_integer() else limit_mb
        raise ApiError(413, "FILE_TOO_LARGE", f"The file is larger than {limit_label} MB.")

    if not data:
        raise ApiError(400, "INVALID_IMAGE", "Uploaded file is empty.")

    magic_hex = data[:12].hex()
    sniffed = sniff_image_format(data)
    if sniffed is None or sniffed not in allowed_formats:
        logger.warning(
            "Rejected unsupported image upload (bytes=%d, magic=%s, sniffed=%s)",
            len(data),
            magic_hex,
            sniffed,
        )
        raise ApiError(
            415,
            "UNSUPPORTED_FILE_TYPE",
            "The file must be a JPEG, PNG, WebP, or HEIC/HEIF image.",
        )

    if sniffed == "HEIF" and not ensure_heif_registered():
        raise ApiError(
            503,
            "HEIF_DECODER_UNAVAILABLE",
            "HEIC/HEIF decoding is unavailable on this server.",
        )

    try:
        image = Image.open(io.BytesIO(data))
        raw_format = image.format
        # Apple/camera multi-picture JPEGs (MPO) share the JPEG SOI header and decode frame 0 as JPEG.
        detected_format = "JPEG" if raw_format == "MPO" and sniffed == "JPEG" else raw_format
        if detected_format not in allowed_formats:
            raise ApiError(
                415,
                "UNSUPPORTED_FILE_TYPE",
                f"Format {raw_format or 'unknown'} is not allowed. "
                "The file must be a JPEG, PNG, WebP, or HEIC/HEIF image.",
            )
        if image.width <= 0 or image.height <= 0:
            raise ApiError(400, "INVALID_IMAGE", "The image has invalid dimensions.")
        if image.width * image.height > pixel_limit:
            raise ApiError(400, "IMAGE_TOO_LARGE", "The image has too many pixels.")
        image.load()
    except ApiError:
        raise
    except Image.DecompressionBombError as exc:
        raise ApiError(400, "IMAGE_TOO_LARGE", "The image exceeds the maximum allowed pixel limit.") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        logger.warning(
            "Image decode failed (bytes=%d, magic=%s, sniffed=%s): %s: %s",
            len(data),
            magic_hex,
            sniffed,
            type(exc).__name__,
            exc,
        )
        raise ApiError(400, "INVALID_IMAGE", "The file is not a valid or readable image.") from exc

    logger.debug(
        "Decoded image upload (bytes=%d, format=%s, size=%sx%s, mode=%s)",
        len(data),
        detected_format,
        image.width,
        image.height,
        image.mode,
    )

    try:
        rgb_image = normalize_orientation_and_rgb(image)
        return rgb_image, detected_format
    except Exception as exc:
        logger.error(
            "Internal error normalizing decoded image (format=%s, size=%sx%s, mode=%s): %s: %s",
            detected_format,
            image.width,
            image.height,
            image.mode,
            type(exc).__name__,
            exc,
            exc_info=True,
        )
        raise ApiError(500, "IMAGE_PROCESSING_ERROR", "Internal error while preparing the image.") from exc


def decode_image_to_rgb(data: bytes) -> Image.Image:
    """Decode raw image bytes to an upright RGB PIL image for model inference."""
    rgb_image, _ = validate_and_decode_image(data)
    return rgb_image


def convert_heic_to_jpeg(
    data: bytes,
    *,
    max_input_bytes: int | None = None,
    target_max_bytes: int = 5 * 1024 * 1024,
    max_side_px: int = 2560,
) -> bytes:
    """Convert an uploaded HEIC/HEIF image to an upright JPEG fitting the evidence limit.

    Used as a browser compatibility fallback when a client (such as Chrome or
    Firefox) cannot decode HEIC natively for previewing or evidence upload.
    """
    rgb_image, _ = validate_and_decode_image(
        data,
        max_bytes=max_input_bytes,
        allowed_formats=frozenset({"HEIF"}),
    )

    longest = max(rgb_image.width, rgb_image.height)
    working = rgb_image
    if longest > max_side_px:
        scale = max_side_px / longest
        new_size = (max(1, round(rgb_image.width * scale)), max(1, round(rgb_image.height * scale)))
        working = rgb_image.resize(new_size, Image.Resampling.LANCZOS)

    for quality in (90, 85, 75, 60):
        output = io.BytesIO()
        working.save(output, format="JPEG", quality=quality)
        encoded = output.getvalue()
        if len(encoded) <= target_max_bytes:
            return encoded

    raise ApiError(
        413,
        "FILE_TOO_LARGE",
        "Could not convert the HEIC/HEIF photo under the 5 MB evidence limit.",
    )


def build_dda_preprocess_transform():
    """Return the verified official DDA preprocessing transform.

    Matches `roy-ch/Dual-Data-Alignment` (`Inference/inference.py`):
    - `CenterCrop(336)` (zero-pads images smaller than 336 px)
    - `ToTensor()`
    - CLIP normalization (`mean=(0.48145466, 0.4578275, 0.40821073)`,
      `std=(0.26862954, 0.26130258, 0.27577711)`)
    """
    from torchvision import transforms

    return transforms.Compose(
        [
            transforms.CenterCrop(DDA_INPUT_SIZE),
            transforms.ToTensor(),
            transforms.Normalize(mean=DDA_CLIP_MEAN, std=DDA_CLIP_STD),
        ]
    )


def preprocess_pil_for_dda(image: Image.Image):
    """Apply orientation correction, RGB compositing, and official DDA transforms."""
    rgb_image = normalize_orientation_and_rgb(image)
    transform = build_dda_preprocess_transform()
    return transform(rgb_image)


def preprocess_bytes_for_dda(data: bytes):
    """Validate/decode original bytes and apply official DDA preprocessing."""
    rgb_image = decode_image_to_rgb(data)
    transform = build_dda_preprocess_transform()
    return transform(rgb_image)

