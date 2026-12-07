"""Extract a garment RGBA layer from one RGB render.

These functions do not judge whether a garment looks correct.
Edge inspection stays REVIEW_REQUIRED until a person looks at a real render.
"""

import io
from typing import Literal

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict

from app.domain.errors import IngestionError


class ExtractionResult(BaseModel):
    """Machine result for one extracted layer. Visual status is separate."""

    model_config = ConfigDict(frozen=True)

    width: int
    height: int
    mode: Literal["RGBA"]
    png_bytes: bytes
    transparent_pixels: int
    opaque_pixels: int
    partial_pixels: int
    opaque_rgb_match: bool
    machine_status: Literal["PASS", "FAIL"]
    edge_inspection: Literal["REVIEW_REQUIRED"] = "REVIEW_REQUIRED"
    visual_status: Literal["REVIEW_REQUIRED"] = "REVIEW_REQUIRED"
    review_status: Literal["FAIL", "REVIEW_REQUIRED"]
    detail: str


def garment_alpha(rgb: np.ndarray, soft_distance: int = 24) -> np.ndarray:
    """Build a straight alpha from distance to the corner background colour."""
    if soft_distance < 1:
        raise IngestionError("invalid_extraction", "The soft-edge distance must be at least 1.")
    background = _background_colour(rgb)
    distance = np.max(np.abs(rgb.astype(np.int16) - background), axis=2)
    scaled = (distance.astype(np.int32) * 255) // soft_distance
    return np.clip(scaled, 0, 255).astype(np.uint8)


def refine_mask(alpha: np.ndarray, min_component_area: int = 16) -> np.ndarray:
    """Drop small residue. Interior holes are left open."""
    if min_component_area < 1:
        raise IngestionError("invalid_extraction", "The minimum component area must be at least 1.")
    binary = np.where(alpha > 0, np.uint8(1), np.uint8(0))
    count, labels, stats, _centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)
    keep = np.zeros(binary.shape, dtype=bool)
    for label in range(1, count):
        if int(stats[label, cv2.CC_STAT_AREA]) >= min_component_area:
            keep[labels == label] = True
    refined = alpha.copy()
    refined[~keep] = 0
    return refined


def refine_edges(alpha: np.ndarray) -> np.ndarray:
    """Keep partial alpha only where it touches an opaque garment pixel."""
    opaque = np.where(alpha == 255, np.uint8(1), np.uint8(0))
    near_opaque = cv2.dilate(opaque, np.ones((3, 3), np.uint8), iterations=1).astype(bool)
    partial = (alpha > 0) & (alpha < 255)
    cleaned = alpha.copy()
    cleaned[partial & ~near_opaque] = 0
    return cleaned


def apply_alpha(rgb: np.ndarray, alpha: np.ndarray) -> Image.Image:
    """Attach alpha without changing RGB values."""
    if rgb.shape[:2] != alpha.shape:
        raise IngestionError("invalid_extraction", "The alpha mask does not match the image size.")
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise IngestionError("invalid_extraction", "The source image must be RGB.")
    merged = np.dstack((rgb.astype(np.uint8), alpha.astype(np.uint8)))
    return Image.fromarray(merged, mode="RGBA")


def extract_garment(
    image: Image.Image,
    *,
    soft_distance: int = 24,
    min_component_area: int = 16,
) -> ExtractionResult:
    """Run mask, refine, edge cleanup, and alpha extraction on one render."""
    rgb_image = image.convert("RGB")
    rgb = np.asarray(rgb_image, dtype=np.uint8)
    alpha = refine_edges(refine_mask(garment_alpha(rgb, soft_distance), min_component_area))
    rgba = apply_alpha(rgb, alpha)
    encoded = _encode_png(rgba)
    reloaded = _decode_png(encoded)
    opaque_match = _opaque_rgb_matches(rgb, reloaded)
    transparent = int(np.count_nonzero(alpha == 0))
    opaque = int(np.count_nonzero(alpha == 255))
    partial = int(np.count_nonzero((alpha > 0) & (alpha < 255)))
    machine_ok = transparent > 0 and opaque > 0 and opaque_match and reloaded.mode == "RGBA"
    machine_status: Literal["PASS", "FAIL"] = "PASS" if machine_ok else "FAIL"
    return ExtractionResult(
        width=rgba.width,
        height=rgba.height,
        mode="RGBA",
        png_bytes=encoded,
        transparent_pixels=transparent,
        opaque_pixels=opaque,
        partial_pixels=partial,
        opaque_rgb_match=opaque_match,
        machine_status=machine_status,
        review_status="REVIEW_REQUIRED" if machine_ok else "FAIL",
        detail=(
            "Machine checks cover alpha, openings, and opaque RGB only. "
            "Edge appearance stays REVIEW_REQUIRED until a person inspects a real render."
        ),
    )


def _background_colour(rgb: np.ndarray) -> np.ndarray:
    corners = np.stack((rgb[0, 0], rgb[0, -1], rgb[-1, 0], rgb[-1, -1])).astype(np.int16)
    return np.median(corners, axis=0).astype(np.int16)


def _encode_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _decode_png(content: bytes) -> Image.Image:
    with Image.open(io.BytesIO(content)) as decoded:
        decoded.load()
        return decoded.convert("RGBA")


def _opaque_rgb_matches(source_rgb: np.ndarray, extracted: Image.Image) -> bool:
    extracted_array = np.asarray(extracted, dtype=np.uint8)
    opaque = extracted_array[:, :, 3] == 255
    if not np.any(opaque):
        return False
    return bool(np.array_equal(extracted_array[:, :, :3][opaque], source_rgb[opaque]))
