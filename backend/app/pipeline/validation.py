"""JPEG and PNG validation. Original bytes are never rewritten here."""

import hashlib
import io
import re
from pathlib import Path
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.domain.errors import IngestionError

MediaType = Literal["image/png", "image/jpeg"]

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"
_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class ValidatedImage(BaseModel):
    """A decoded upload plus the untouched original payload."""

    model_config = ConfigDict(frozen=True)

    safe_name: str
    media_type: MediaType
    width: int
    height: int
    mode: str
    exif_transposed: bool
    sha256: str
    original_bytes: bytes
    normalized_png: bytes


def sanitize_filename(filename: str, extension: str) -> str:
    """Reduce a caller-supplied name to a single safe file stem."""
    cleaned = filename.replace("\x00", "").replace("\\", "/")
    base = Path(cleaned).name
    base = _UNSAFE_NAME.sub("_", base).strip("._")
    stem = Path(base).stem if base else "upload"
    stem = stem.strip("._") or "upload"
    return f"{stem[:80]}.{extension}"


def validate_image(
    filename: str,
    content: bytes,
    content_type: str | None,
    settings: Settings,
) -> ValidatedImage:
    """Accept one JPEG or PNG. Reject bad signatures, corrupt data, and limit breaches."""
    if not content:
        raise IngestionError("empty_file", "The uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise IngestionError("file_too_large", "The uploaded file exceeds the size limit.")

    media_type = _detect_media_type(content)
    _check_declared_type(content_type, media_type)
    _check_extension(filename, media_type)

    try:
        image, transposed = _load_normalized(content)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise IngestionError("corrupt_image", "The image could not be decoded.") from exc

    width, height = image.size
    if width < settings.min_image_edge or height < settings.min_image_edge:
        raise IngestionError("image_too_small", "The image is smaller than the minimum edge length.")
    if width > settings.max_image_edge or height > settings.max_image_edge:
        raise IngestionError("image_too_large", "The image exceeds the maximum edge length.")

    extension = "png" if media_type == "image/png" else "jpg"
    normalized = io.BytesIO()
    image.save(normalized, format="PNG")
    return ValidatedImage(
        safe_name=sanitize_filename(filename, extension),
        media_type=media_type,
        width=width,
        height=height,
        mode=image.mode,
        exif_transposed=transposed,
        sha256=hashlib.sha256(content).hexdigest(),
        original_bytes=content,
        normalized_png=normalized.getvalue(),
    )


def _detect_media_type(content: bytes) -> MediaType:
    if content.startswith(_PNG_SIGNATURE):
        return "image/png"
    if content.startswith(_JPEG_SIGNATURE):
        return "image/jpeg"
    raise IngestionError("unsupported_format", "Only JPEG and PNG images are accepted.")


def _check_declared_type(content_type: str | None, media_type: MediaType) -> None:
    if content_type is None or not content_type.strip():
        return
    declared = content_type.split(";", 1)[0].strip().lower()
    aliases = {"image/jpg": "image/jpeg"}
    declared = aliases.get(declared, declared)
    if declared != media_type:
        raise IngestionError("media_type_mismatch", "The declared media type does not match the file signature.")


def _check_extension(filename: str, media_type: MediaType) -> None:
    suffix = Path(filename.replace("\\", "/")).suffix.lower()
    if suffix == "":
        return
    expected = {".png"} if media_type == "image/png" else {".jpg", ".jpeg"}
    if suffix not in expected:
        raise IngestionError("extension_mismatch", "The filename extension does not match the file signature.")


def _load_normalized(content: bytes) -> tuple[Image.Image, bool]:
    with Image.open(io.BytesIO(content)) as probe:
        probe.verify()
    with Image.open(io.BytesIO(content)) as image:
        image.load()
        orientation = image.getexif().get(274)
        oriented = ImageOps.exif_transpose(image)
        if oriented is None:
            oriented = image
        transposed = orientation not in (None, 1)
        return oriented.copy(), transposed
