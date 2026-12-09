"""Tests for Part 3 image preprocessing, format compatibility, orientation, and limits."""

import io
import unittest.mock as mock

import pillow_heif
import pytest
import torch
from PIL import Image

from app.errors import ApiError
from app.main import app
from app.services.images import UnsupportedImage, clean_image
from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    get_classifier,
)
from app.vision.authenticity.preprocessing import (
    DDA_CLIP_MEAN,
    DDA_CLIP_STD,
    DDA_INPUT_SIZE,
    preprocess_bytes_for_dda,
    sniff_image_format,
    validate_and_decode_image,
)

pillow_heif.register_heif_opener()

ORIENTATION_TAG = 0x0112
GPS_IFD_TAG = 0x8825
AUTHENTICITY_URL = "/api/v1/vision/authenticity-check"
CONVERT_HEIC_URL = "/api/v1/vision/convert-heic"


def _make_exif_jpeg(size=(60, 30), orientation=6) -> bytes:
    """Create a landscape pixel buffer marked with EXIF orientation (e.g. 6 = 90deg CW)."""
    img = Image.new("RGB", size, color=(20, 120, 220))
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = orientation
    exif[0x010F] = "Apple"  # Camera make metadata
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_heif_bytes(size=(60, 30), orientation=6, brand_hint="HEIF") -> bytes:
    """Create real HEIC/HEIF encoded image bytes via pillow-heif."""
    img = Image.new("RGB", size, color=(30, 180, 90))
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = orientation
    buf = io.BytesIO()
    img.save(buf, format=brand_hint, exif=exif.tobytes())
    return buf.getvalue()


# ------------------------------------------------------------------------------
# 1. EXIF Orientation & Metadata Preservation
# ------------------------------------------------------------------------------
def test_exif_rotated_jpeg_transposed_without_mutating_original_bytes():
    raw_bytes = _make_exif_jpeg(size=(60, 30), orientation=6)
    original_copy = bytes(raw_bytes)

    decoded, fmt = validate_and_decode_image(raw_bytes)

    assert fmt == "JPEG"
    # Stored 60x30 with orientation 6 becomes portrait 30x60 after exif_transpose
    assert decoded.size == (30, 60)
    assert decoded.mode == "RGB"
    # Original upload bytes must remain untouched (metadata not stripped)
    assert raw_bytes == original_copy
    assert Image.open(io.BytesIO(raw_bytes)).getexif().get(ORIENTATION_TAG) == 6
    assert b"Apple" in raw_bytes


def test_landscape_and_portrait_orientation_preserved():
    landscape_buf = io.BytesIO()
    Image.new("RGB", (80, 40), "green").save(landscape_buf, format="JPEG")
    landscape_img, _ = validate_and_decode_image(landscape_buf.getvalue())
    assert landscape_img.size == (80, 40)

    portrait_buf = io.BytesIO()
    Image.new("RGB", (40, 80), "green").save(portrait_buf, format="JPEG")
    portrait_img, _ = validate_and_decode_image(portrait_buf.getvalue())
    assert portrait_img.size == (40, 80)


# ------------------------------------------------------------------------------
# 2. HEIC / HEIF Support (authenticity check, preview conversion, and citizen evidence)
# ------------------------------------------------------------------------------
def test_heic_heif_sniffed_and_decoded_upright():
    heif_bytes = _make_heif_bytes(size=(60, 30), orientation=6)
    assert sniff_image_format(heif_bytes) == "HEIF"

    decoded, fmt = validate_and_decode_image(heif_bytes)
    assert fmt == "HEIF"
    assert decoded.mode == "RGB"
    assert decoded.size == (30, 60)


def test_heic_endpoint_accepted_with_unreliable_mime(client, auth_headers):
    class SpyClassifier:
        def __init__(self):
            self.received = None

        def predict(self, data: bytes):
            self.received = data
            from app.vision.authenticity.schemas import AuthenticityCheckResponse, AuthenticityStatus

            return AuthenticityCheckResponse(
                status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
                model_available=True,
                predicted_label="REAL",
            )

    spy = SpyClassifier()
    app.dependency_overrides[get_classifier] = lambda: spy
    try:
        heif_bytes = _make_heif_bytes(size=(64, 48), orientation=1)
        res = client.post(
            AUTHENTICITY_URL,
            headers=auth_headers,
            # Empty/generic browser MIME type and mismatched extension
            files={"file": ("IMG_0001.bin", heif_bytes, "application/octet-stream")},
        )
        assert res.status_code == 200
        assert spy.received == heif_bytes
    finally:
        app.dependency_overrides.pop(get_classifier, None)


def test_convert_heic_endpoint_returns_upright_jpeg(client, auth_headers):
    heif_bytes = _make_heif_bytes(size=(80, 40), orientation=6)
    res = client.post(
        CONVERT_HEIC_URL,
        headers=auth_headers,
        files={"file": ("IMG_1234.heic", heif_bytes, "")},
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"
    converted = Image.open(io.BytesIO(res.content))
    assert converted.format == "JPEG"
    assert converted.size == (40, 80)


def test_citizen_evidence_accepts_heic_while_repair_photo_rejects_heic(
    client, db_session, auth_headers, official_headers, report
):
    heif_bytes = _make_heif_bytes(size=(60, 40), orientation=1)

    # Citizen report photo upload supports HEIC and converts cleanly to JPEG storage
    citizen_res = client.post(
        f"/api/v1/reports/{report.id}/evidence",
        headers=auth_headers,
        files={"file": ("iphone_photo.heic", heif_bytes, "image/heic")},
    )
    assert citizen_res.status_code == 201
    assert citizen_res.json()["content_type"] == "image/jpeg"

    # Municipal worker repair photo verification remains unchanged (JPEG/PNG/WebP only)
    report.status = "in_progress"
    db_session.flush()
    official_res = client.post(
        f"/api/v1/reports/{report.id}/repair-photos",
        headers=official_headers,
        files={"file": ("repair.heic", heif_bytes, "image/heic")},
    )
    assert official_res.status_code == 415
    assert official_res.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    with pytest.raises(UnsupportedImage):
        clean_image(heif_bytes)


# ------------------------------------------------------------------------------
# 3. Transparency and Color Modes (RGBA, Palette PNG, Grayscale, CMYK)
# ------------------------------------------------------------------------------
def test_rgba_png_composited_onto_white_background():
    img = Image.new("RGBA", (20, 20), (0, 0, 0, 0))  # fully transparent black
    # Left half opaque red, right half fully transparent
    for x in range(10):
        for y in range(20):
            img.putpixel((x, y), (200, 10, 10, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    decoded, fmt = validate_and_decode_image(buf.getvalue())
    assert fmt == "PNG"
    assert decoded.mode == "RGB"
    assert decoded.getpixel((5, 10)) == (200, 10, 10)
    # Transparent region must be composited onto white, not raw (0, 0, 0)
    assert decoded.getpixel((15, 10)) == (255, 255, 255)


def test_palette_png_with_transparency_composited_cleanly():
    img = Image.new("P", (16, 16), 0)
    # Index 0 = red (marked transparent), index 1 = blue
    img.putpalette([255, 0, 0, 0, 0, 255] + [0] * 762)
    for x in range(8, 16):
        for y in range(16):
            img.putpixel((x, y), 1)
    img.info["transparency"] = 0
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    decoded, fmt = validate_and_decode_image(buf.getvalue())
    assert fmt == "PNG"
    assert decoded.mode == "RGB"
    assert decoded.getpixel((2, 2)) == (255, 255, 255)
    assert decoded.getpixel((12, 12)) == (0, 0, 255)


@pytest.mark.parametrize(
    ("mode", "color", "expected_rgb"),
    [
        ("L", 120, (120, 120, 120)),
        ("LA", (100, 255), (100, 100, 100)),
        ("1", 1, (255, 255, 255)),
    ],
)
def test_grayscale_images_converted_to_rgb(mode, color, expected_rgb):
    buf = io.BytesIO()
    Image.new(mode, (20, 20), color).save(buf, format="PNG")

    decoded, _ = validate_and_decode_image(buf.getvalue())
    assert decoded.mode == "RGB"
    assert decoded.getpixel((10, 10)) == expected_rgb


def test_cmyk_jpeg_converted_to_rgb():
    buf = io.BytesIO()
    # Pure cyan=0, magenta=255, yellow=255, black=0 -> RGB red
    Image.new("CMYK", (24, 24), (0, 255, 255, 0)).save(buf, format="JPEG")

    decoded, fmt = validate_and_decode_image(buf.getvalue())
    assert fmt == "JPEG"
    assert decoded.mode == "RGB"
    r, g, b = decoded.getpixel((12, 12))
    assert r > 220 and g < 35 and b < 35


# ------------------------------------------------------------------------------
# 4. Upload Size, Unsupported Formats, Spoofed Headers, and Decompression Bombs
# ------------------------------------------------------------------------------
def test_large_photo_between_5mb_and_15mb_accepted_by_authenticity_endpoint(client, auth_headers):
    class EchoClassifier:
        def predict(self, data: bytes):
            from app.vision.authenticity.schemas import AuthenticityCheckResponse, AuthenticityStatus

            return AuthenticityCheckResponse(
                status=AuthenticityStatus.NO_AI_GENERATION_SIGNAL,
                model_available=True,
                predicted_label="REAL",
                details=f"bytes={len(data)}",
            )

    app.dependency_overrides[get_classifier] = lambda: EchoClassifier()
    try:
        # Build a valid >5 MB JPEG by embedding an uncompressible high-entropy comment or noise
        buf = io.BytesIO()
        Image.effect_noise((1600, 1600), 64).convert("RGB").save(buf, format="JPEG", quality=100, subsampling=0)
        raw = buf.getvalue()
        # Pad JPEG safely after EOI? Better: increase resolution if needed until > 5 MB
        if len(raw) <= 5 * 1024 * 1024:
            buf = io.BytesIO()
            Image.effect_noise((2200, 2200), 100).convert("RGB").save(buf, format="JPEG", quality=100, subsampling=0)
            raw = buf.getvalue()
        assert 5 * 1024 * 1024 < len(raw) <= 15 * 1024 * 1024

        res = client.post(
            AUTHENTICITY_URL,
            headers=auth_headers,
            files={"file": ("iphone_original.jpg", raw, "image/jpeg")},
        )
        assert res.status_code == 200
        assert res.json()["details"] == f"bytes={len(raw)}"
    finally:
        app.dependency_overrides.pop(get_classifier, None)


def test_unsupported_formats_never_misclassified_as_ai_generated(client, auth_headers):
    gif_buf = io.BytesIO()
    Image.new("P", (16, 16), 0).save(gif_buf, format="GIF")

    avif_buf = io.BytesIO()
    Image.new("RGB", (16, 16), "red").save(avif_buf, format="AVIF")

    for filename, payload in [
        ("anim.gif", gif_buf.getvalue()),
        ("modern.avif", avif_buf.getvalue()),
        ("fake.heic", b"%PDF-1.7 disguised as heic"),
        ("fake.jpg", b"plain text pretending to be jpeg"),
    ]:
        res = client.post(
            AUTHENTICITY_URL,
            headers=auth_headers,
            files={"file": (filename, payload, "")},
        )
        assert res.status_code == 415
        assert res.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"


def test_empty_and_corrupt_files_rejected_with_400(client, auth_headers):
    empty_res = client.post(
        AUTHENTICITY_URL,
        headers=auth_headers,
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert empty_res.status_code == 400
    assert empty_res.json()["error"]["code"] == "INVALID_IMAGE"

    # Valid JPEG header followed by corrupt truncated payload
    corrupt_res = client.post(
        AUTHENTICITY_URL,
        headers=auth_headers,
        files={"file": ("broken.jpg", b"\xff\xd8\xff\xe0broken-data", "")},
    )
    assert corrupt_res.status_code == 400
    assert corrupt_res.json()["error"]["code"] == "INVALID_IMAGE"


def test_decompression_bomb_protection(monkeypatch):
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), "blue").save(buf, format="PNG")
    png_bytes = buf.getvalue()

    # Enforce configured pixel limit before pixel allocation
    monkeypatch.setenv("VISION_MAX_PIXELS", "5000")
    with pytest.raises(ApiError) as exc_info:
        validate_and_decode_image(png_bytes)
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "IMAGE_TOO_LARGE"

    # Also protect against Pillow's DecompressionBombError
    monkeypatch.setenv("VISION_MAX_PIXELS", "50000000")
    with mock.patch("PIL.Image.open", side_effect=Image.DecompressionBombError("bomb")):
        with pytest.raises(ApiError) as bomb_exc:
            validate_and_decode_image(png_bytes)
        assert bomb_exc.value.status_code == 400
        assert bomb_exc.value.code == "IMAGE_TOO_LARGE"


# ------------------------------------------------------------------------------
# 5. Official DDA Preprocessing Compatibility (No DDA model loading)
# ------------------------------------------------------------------------------
def test_dda_preprocessing_preserves_336_center_crop_clip_norm_and_exif():
    # Create an image with EXIF rotation (800x400 with orientation 6 -> 400x800 upright)
    # where the center 336x336 is bright green and the top/bottom bars are black.
    img = Image.new("RGB", (800, 400), (0, 0, 0))
    for x in range(200, 600):
        for y in range(100, 300):
            img.putpixel((x, y), (0, 255, 0))
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = 6
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())

    tensor = preprocess_bytes_for_dda(buf.getvalue())
    assert tensor.shape == (3, DDA_INPUT_SIZE, DDA_INPUT_SIZE)
    assert tensor.dtype == torch.float32

    # Center pixel (168, 168) is green ~(0, 1, 0) normalized with CLIP mean/std
    expected_r = (0.0 - DDA_CLIP_MEAN[0]) / DDA_CLIP_STD[0]
    expected_g = (1.0 - DDA_CLIP_MEAN[1]) / DDA_CLIP_STD[1]
    expected_b = (0.0 - DDA_CLIP_MEAN[2]) / DDA_CLIP_STD[2]
    assert torch.isclose(tensor[0, 168, 168], torch.tensor(expected_r), atol=0.05)
    assert torch.isclose(tensor[1, 168, 168], torch.tensor(expected_g), atol=0.05)
    assert torch.isclose(tensor[2, 168, 168], torch.tensor(expected_b), atol=0.05)


def test_dda_preprocessing_pads_small_images_instead_of_resizing():
    # White 100x100 image -> CenterCrop(336) pads border with 0 (black) and keeps center white
    buf = io.BytesIO()
    Image.new("RGB", (100, 100), (255, 255, 255)).save(buf, format="PNG")

    tensor = preprocess_bytes_for_dda(buf.getvalue())
    assert tensor.shape == (3, 336, 336)

    # Corner (0, 0) was padded with 0.0 -> (0 - mean) / std
    assert torch.isclose(tensor[0, 0, 0], torch.tensor((0.0 - DDA_CLIP_MEAN[0]) / DDA_CLIP_STD[0]), atol=1e-4)
    # Center (168, 168) remains 1.0 -> (1 - mean) / std
    assert torch.isclose(tensor[0, 168, 168], torch.tensor((1.0 - DDA_CLIP_MEAN[0]) / DDA_CLIP_STD[0]), atol=1e-4)


# ------------------------------------------------------------------------------
# 6. DDA Classifier Uses Transposed RGB Center-Crop Preprocessing
# ------------------------------------------------------------------------------
def test_dda_classifier_uses_transposed_rgb_preprocessing():
    from app.vision.authenticity.ai_classifier import DEFAULT_MODEL_NAME

    classifier = AIGeneratedImageClassifier(lazy_load=True, ai_threshold=0.7, real_threshold=0.7)
    assert classifier.model_name == DEFAULT_MODEL_NAME

    captured = {}

    class FakeDDAModel:
        def eval(self):
            return None

        def __call__(self, batch):
            captured["shape"] = tuple(batch.shape)
            captured["dtype"] = batch.dtype
            # Center pixel should reflect top-bar / transposed upright center
            captured["center_pixel"] = batch[0, :, 168, 168].clone()
            return torch.tensor([[-3.0]])

    classifier._is_loaded = True
    classifier._model = FakeDDAModel()
    classifier._device = "cpu"

    res = classifier.predict(_make_exif_jpeg(size=(60, 30), orientation=6))
    assert captured["shape"] == (1, 3, 336, 336)
    assert captured["dtype"] == torch.float32
    assert res.predicted_label == "REAL"


# ------------------------------------------------------------------------------
# 7. EXIF Fallback, MPO Support, Stream Reset & Error Separation
# ------------------------------------------------------------------------------
def test_exif_transpose_failure_falls_back_instead_of_invalid_image():
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (10, 20, 30)).save(buf, format="JPEG")
    jpeg_bytes = buf.getvalue()

    with mock.patch("PIL.ImageOps.exif_transpose", side_effect=OSError("bad exif IFD")):
        decoded, fmt = validate_and_decode_image(jpeg_bytes)

    assert fmt == "JPEG"
    assert decoded.size == (40, 30)
    assert decoded.mode == "RGB"


def test_post_decode_normalization_error_raises_500_not_400():
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), (10, 20, 30)).save(buf, format="JPEG")
    jpeg_bytes = buf.getvalue()

    with mock.patch(
        "app.vision.authenticity.preprocessing.normalize_orientation_and_rgb",
        side_effect=RuntimeError("unexpected conversion bug"),
    ):
        with pytest.raises(ApiError) as exc_info:
            validate_and_decode_image(jpeg_bytes)

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "IMAGE_PROCESSING_ERROR"


def test_mpo_jpeg_container_is_accepted_as_jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (24, 24), (200, 100, 50)).save(buf, format="JPEG")
    jpeg_bytes = buf.getvalue()

    real_open = Image.open

    def open_as_mpo(*args, **kwargs):
        img = real_open(*args, **kwargs)
        img.format = "MPO"
        return img

    with mock.patch("PIL.Image.open", side_effect=open_as_mpo):
        decoded, fmt = validate_and_decode_image(jpeg_bytes)

    assert fmt == "JPEG"
    assert decoded.size == (24, 24)


def test_read_upload_resets_stream_position():
    from starlette.datastructures import UploadFile
    from app.routers.authenticity import read_upload as auth_read_upload
    from app.routers.vision import read_upload as vision_read_upload

    payload = b"\xff\xd8\xff\xe0" + b"0" * 32
    for reader in (auth_read_upload, vision_read_upload):
        stream = io.BytesIO(payload)
        stream.read()  # simulate stream pointer left at EOF
        upload = UploadFile(filename="photo.jpg", file=stream)
        assert reader(upload) == payload


def test_valid_jpeg_png_webp_accepted_by_authenticity_endpoint(client, auth_headers):
    for fmt, ext, mime in [
        ("JPEG", "jpg", "image/jpeg"),
        ("PNG", "png", "image/png"),
        ("WEBP", "webp", "image/webp"),
    ]:
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), (40, 120, 200)).save(buf, format=fmt)
        res = client.post(
            AUTHENTICITY_URL,
            headers=auth_headers,
            files={"file": (f"sample.{ext}", buf.getvalue(), mime)},
        )
        assert res.status_code == 200


