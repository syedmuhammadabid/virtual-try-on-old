"""Validate aligned PNG deliverables and write a quality report.

A passing machine check does not mean the garment looks correct.
"""

import json
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict

from app.pipeline.bounds import BoundingBox

Status = Literal["PASS", "FAIL", "REVIEW_REQUIRED"]
_MACHINE_EXCLUSIONS = {"alpha_edge", "review_status"}


class QualityCheck(BaseModel):
    """One required check."""

    model_config = ConfigDict(frozen=True)

    name: str
    status: Status
    detail: str


class QualityReport(BaseModel):
    """Report written next to the deliverables. Filenames are not host paths."""

    model_config = ConfigDict(frozen=True)

    product_name: str
    width: int
    height: int
    synthetic_fixture: bool
    source_filename: str | None
    checks: tuple[QualityCheck, ...]
    machine_status: Literal["PASS", "FAIL"]
    visual_status: Literal["REVIEW_REQUIRED"] = "REVIEW_REQUIRED"
    review_status: Literal["FAIL", "REVIEW_REQUIRED"]


def evaluate_outputs(
    *,
    product_name: str,
    reference_size: tuple[int, int],
    original_mannequin: Image.Image,
    mannequin_output: Image.Image,
    transparent: Image.Image,
    overlay: Image.Image,
    placement: BoundingBox | None,
    mannequin_path: Path | None = None,
    transparent_path: Path | None = None,
    overlay_path: Path | None = None,
    source_filename: str | None = None,
    synthetic_fixture: bool = False,
) -> QualityReport:
    """Run the ten checks. Edge appearance stays REVIEW_REQUIRED."""
    reference = (reference_size[0], reference_size[1])
    base = np.asarray(original_mannequin.convert("RGB"), dtype=np.uint8)
    mannequin_rgb = np.asarray(mannequin_output.convert("RGB"), dtype=np.uint8)
    layer = np.asarray(transparent.convert("RGBA"), dtype=np.uint8)
    overlay_rgb = np.asarray(overlay.convert("RGB"), dtype=np.uint8)
    checks = [
        _canvas(reference, mannequin_output.size, transparent.size, overlay.size),
        _alpha_channel(transparent),
        _transparent_background(layer),
        _bounding_boxes(base, mannequin_rgb, layer),
        _opaque_rgb(mannequin_rgb, overlay_rgb, layer),
        _alpha_edge(layer),
        _clipping(layer),
        _placement(layer, placement, reference),
        _file_integrity(reference, mannequin_path, transparent_path, overlay_path),
    ]
    machine_status: Literal["PASS", "FAIL"] = "PASS" if _machine_passed(checks) else "FAIL"
    review_status: Literal["FAIL", "REVIEW_REQUIRED"] = "REVIEW_REQUIRED" if machine_status == "PASS" else "FAIL"
    review_detail = (
        "Machine checks passed. Visual garment quality still requires a person."
        if review_status == "REVIEW_REQUIRED"
        else "One or more machine checks failed."
    )
    checks.append(QualityCheck(name="review_status", status=review_status, detail=review_detail))
    return QualityReport(
        product_name=product_name,
        width=reference[0],
        height=reference[1],
        synthetic_fixture=synthetic_fixture,
        source_filename=source_filename,
        checks=tuple(checks),
        machine_status=machine_status,
        review_status=review_status,
    )


def write_quality_report(report: QualityReport, output_dir: Path, filename: str) -> str:
    """Write the report JSON using only the filename, not a caller-supplied path."""
    from app.pipeline.composite import safe_output_path

    path = safe_output_path(output_dir, filename)
    path.write_text(json.dumps(report.model_dump(), indent=2), encoding="utf-8")
    return path.name


def _machine_passed(checks: list[QualityCheck]) -> bool:
    return all(check.status == "PASS" for check in checks if check.name not in _MACHINE_EXCLUSIONS)


def _canvas(
    reference: tuple[int, int],
    mannequin_size: tuple[int, int],
    transparent_size: tuple[int, int],
    overlay_size: tuple[int, int],
) -> QualityCheck:
    same = mannequin_size == transparent_size == overlay_size == reference
    return QualityCheck(
        name="canvas_dimensions",
        status="PASS" if same else "FAIL",
        detail=f"Reference {reference[0]}x{reference[1]}.",
    )


def _alpha_channel(transparent: Image.Image) -> QualityCheck:
    bands = transparent.getbands()
    valid = transparent.mode == "RGBA" and "A" in bands
    return QualityCheck(
        name="alpha_channel",
        status="PASS" if valid else "FAIL",
        detail="Transparent output is RGBA." if valid else "Transparent output has no alpha channel.",
    )


def _transparent_background(layer: np.ndarray) -> QualityCheck:
    present = bool(np.any(layer[:, :, 3] == 0))
    return QualityCheck(
        name="transparent_background",
        status="PASS" if present else "FAIL",
        detail="Transparent pixels are present." if present else "The garment layer has no transparent pixels.",
    )


def _bounding_boxes(base: np.ndarray, mannequin_rgb: np.ndarray, layer: np.ndarray) -> QualityCheck:
    if base.shape[:2] != mannequin_rgb.shape[:2] or mannequin_rgb.shape[:2] != layer.shape[:2]:
        return QualityCheck(name="bounding_box", status="FAIL", detail="Garment bounds diverged.")
    opaque = layer[:, :, 3] == 255
    changed = np.any(mannequin_rgb != base, axis=2)
    opaque_box = _mask_box(opaque)
    changed_box = _mask_box(changed)
    same = opaque_box == changed_box
    return QualityCheck(
        name="bounding_box",
        status="PASS" if same else "FAIL",
        detail="Opaque garment bounds match the pixels changed on the mannequin." if same else "Garment bounds diverged.",
    )


def _opaque_rgb(mannequin_rgb: np.ndarray, overlay_rgb: np.ndarray, layer: np.ndarray) -> QualityCheck:
    if mannequin_rgb.shape[:2] != layer.shape[:2] or mannequin_rgb.shape != overlay_rgb.shape:
        return QualityCheck(name="opaque_rgb", status="FAIL", detail="Deliverable arrays do not share a canvas.")
    opaque = layer[:, :, 3] == 255
    rgb_match = not np.any(opaque) or bool(np.array_equal(mannequin_rgb[opaque], layer[:, :, :3][opaque]))
    overlay_match = bool(np.array_equal(mannequin_rgb, overlay_rgb))
    passed = rgb_match and overlay_match
    detail = (
        "Opaque garment RGB matches the mannequin output, and the overlay matches that output."
        if passed
        else "Opaque RGB drifted, or the overlay was not built from the same blend."
    )
    return QualityCheck(name="opaque_rgb", status="PASS" if passed else "FAIL", detail=detail)


def _alpha_edge(layer: np.ndarray) -> QualityCheck:
    partial = int(np.count_nonzero((layer[:, :, 3] > 0) & (layer[:, :, 3] < 255)))
    return QualityCheck(
        name="alpha_edge",
        status="REVIEW_REQUIRED",
        detail=f"{partial} partial-alpha pixels. Edge appearance is not a machine pass.",
    )


def _clipping(layer: np.ndarray) -> QualityCheck:
    alpha = layer[:, :, 3]
    touches = bool(np.any(alpha[0, :]) or np.any(alpha[-1, :]) or np.any(alpha[:, 0]) or np.any(alpha[:, -1]))
    return QualityCheck(
        name="clipping",
        status="FAIL" if touches else "PASS",
        detail="Garment alpha touches the canvas border." if touches else "Garment alpha is inset from the canvas border.",
    )


def _placement(layer: np.ndarray, placement: BoundingBox | None, reference: tuple[int, int]) -> QualityCheck:
    box = _mask_box(layer[:, :, 3] == 255)
    if placement is None or box is None:
        return QualityCheck(
            name="placement",
            status="REVIEW_REQUIRED",
            detail="No placement region was available to compare.",
        )
    canvas = BoundingBox(x=0, y=0, width=reference[0], height=reference[1])
    inside = canvas.contains(placement) and placement.contains(box)
    return QualityCheck(
        name="placement",
        status="PASS" if inside else "FAIL",
        detail="Opaque garment bounds sit inside the placement region." if inside else "The garment misses the placement region.",
    )


def _file_integrity(
    reference: tuple[int, int],
    mannequin_path: Path | None,
    transparent_path: Path | None,
    overlay_path: Path | None,
) -> QualityCheck:
    paths = (mannequin_path, transparent_path, overlay_path)
    if any(path is None for path in paths):
        return QualityCheck(name="file_integrity", status="FAIL", detail="An output file is missing.")
    try:
        for path, expect_alpha in (
            (mannequin_path, False),
            (transparent_path, True),
            (overlay_path, False),
        ):
            assert path is not None
            _assert_png(path, reference, expect_alpha=expect_alpha)
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        return QualityCheck(name="file_integrity", status="FAIL", detail=str(exc)[:180])
    return QualityCheck(name="file_integrity", status="PASS", detail="PNG files reopen at the reference size.")


def _assert_png(path: Path, reference: tuple[int, int], *, expect_alpha: bool) -> None:
    if path.suffix.lower() != ".png" or not path.is_file():
        raise ValueError("Output is not a PNG file.")
    with Image.open(path) as image:
        image.load()
        if image.format != "PNG" or image.size != reference:
            raise ValueError("PNG size or format is wrong.")
        if expect_alpha and image.mode != "RGBA":
            raise ValueError("Transparent PNG is not RGBA.")
        if not expect_alpha and image.mode != "RGB":
            raise ValueError("Flattened PNG is not RGB.")


def _mask_box(mask: np.ndarray) -> BoundingBox | None:
    points = cv2.findNonZero(mask.astype(np.uint8))
    if points is None:
        return None
    x, y, width, height = cv2.boundingRect(points)
    return BoundingBox(x=int(x), y=int(y), width=int(width), height=int(height))
