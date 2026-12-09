"""API router for computer vision endpoints, including AI image authenticity checks."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.config import vision_max_upload_bytes
from app.dependencies import CurrentUser
from app.vision.authenticity.ai_classifier import (
    AIGeneratedImageClassifier,
    get_classifier,
)
from app.vision.authenticity.schemas import AuthenticityCheckResponse
from app.vision.authenticity.service import (
    check_image_authenticity,
    convert_heic_upload_for_preview,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/vision", tags=["vision"])

ClassifierDep = Annotated[AIGeneratedImageClassifier, Depends(get_classifier)]


def read_upload(file: UploadFile) -> bytes:
    """Reset stream to byte 0 and read upload content up to limit + 1 byte."""
    file.file.seek(0)
    data = file.file.read(vision_max_upload_bytes() + 1)
    logger.debug(
        "Read vision upload (filename=%r, content_type=%r, bytes=%d)",
        file.filename,
        file.content_type,
        len(data),
    )
    return data


@router.post("/authenticity-check", response_model=AuthenticityCheckResponse)
def check_authenticity(
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    classifier: ClassifierDep,
) -> AuthenticityCheckResponse:
    """Check an uploaded image for AI generation artifacts.

    Accepts JPEG, PNG, WebP, or HEIC/HEIF up to VISION_MAX_UPLOAD_BYTES (15 MB default).
    Receives and processes original uploaded bytes prior to EXIF stripping or storage
    re-encoding. Returns probabilistic scores and an advisory warning.
    """
    raw_data = read_upload(file)
    return check_image_authenticity(raw_data, classifier)


@router.post("/convert-heic")
def convert_heic(
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
) -> Response:
    """Convert a citizen's HEIC/HEIF photo into a <= 5 MB upright JPEG preview/upload."""
    raw_data = read_upload(file)
    jpeg_bytes = convert_heic_upload_for_preview(raw_data)
    return Response(
        content=jpeg_bytes,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )

