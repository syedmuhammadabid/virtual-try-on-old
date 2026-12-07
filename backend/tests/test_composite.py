"""Compositing tests. The garment patch is synthetic. It is not a try-on render."""

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.config import Settings, repo_root
from app.domain.errors import IngestionError
from app.pipeline.bounds import BoundingBox
from app.pipeline.composite import composite_layer, product_slug, write_composite
from app.pipeline.mannequin import MANNEQUIN_HEIGHT, MANNEQUIN_WIDTH, analyze_mannequin
from app.quality.report import evaluate_outputs, write_quality_report

MANNEQUIN = repo_root() / "assets" / "00_mannequin" / "men_mannequin.png"


def _settings(tmp_path: Path) -> Settings:
    return Settings(storage_dir=tmp_path / "storage", assets_dir=repo_root() / "assets")


def _patch(size: tuple[int, int], box: tuple[int, int, int, int], colour: tuple[int, int, int] = (200, 10, 10)) -> Image.Image:
    layer = np.zeros((size[1], size[0], 4), dtype=np.uint8)
    x, y, width, height = box
    layer[y : y + height, x : x + width] = (*colour, 255)
    return Image.fromarray(layer, mode="RGBA")


def _check(report, name: str) -> str:
    return next(item.status for item in report.checks if item.name == name)


def test_slug_drops_path_pieces() -> None:
    assert product_slug(r"..\..\Midnight Blue") == "midnight_blue"


def test_layer_is_not_resized_to_fix_a_canvas_mismatch() -> None:
    mannequin = Image.new("RGB", (40, 50), (20, 20, 20))
    layer = _patch((30, 50), (4, 4, 8, 8))

    try:
        composite_layer(mannequin, layer)
    except IngestionError as exc:
        assert exc.code == "canvas_mismatch"
    else:
        raise AssertionError("A mismatched layer was accepted.")

    assert mannequin.size == (40, 50)


def test_real_mannequin_canvas_keeps_one_layer_alignment(tmp_path: Path) -> None:
    before = hashlib.sha256(MANNEQUIN.read_bytes()).hexdigest()
    analysis = analyze_mannequin(_settings(tmp_path))
    torso = next(region.box for region in analysis.regions if region.name == "torso")
    assert torso.width > 30 and torso.height > 30
    origin = (torso.x + 8, torso.y + 8, 24, 16)
    with Image.open(MANNEQUIN) as source:
        source.load()
        mannequin = source.convert("RGB")
    assert mannequin.size == (MANNEQUIN_WIDTH, MANNEQUIN_HEIGHT)
    layer = _patch(mannequin.size, origin)
    images = composite_layer(mannequin, layer)
    filenames = write_composite(images, tmp_path / "out", "../midnight")

    output = tmp_path / "out"
    report = evaluate_outputs(
        product_name="midnight",
        reference_size=mannequin.size,
        original_mannequin=mannequin,
        mannequin_output=images.mannequin,
        transparent=images.transparent,
        overlay=images.overlay,
        placement=torso,
        mannequin_path=output / filenames["mannequin"],
        transparent_path=output / filenames["transparent"],
        overlay_path=output / filenames["overlay"],
        source_filename=filenames["source"],
        synthetic_fixture=True,
    )
    report_name = write_quality_report(report, output, "midnight_quality_report.json")

    assert images.mannequin.size == images.transparent.size == (1122, 1402)
    assert report.machine_status == "PASS"
    assert report.visual_status == "REVIEW_REQUIRED"
    assert report.review_status == "REVIEW_REQUIRED"
    assert _check(report, "canvas_dimensions") == "PASS"
    assert _check(report, "alpha_channel") == "PASS"
    assert _check(report, "transparent_background") == "PASS"
    assert _check(report, "bounding_box") == "PASS"
    assert _check(report, "opaque_rgb") == "PASS"
    assert _check(report, "alpha_edge") == "REVIEW_REQUIRED"
    assert _check(report, "clipping") == "PASS"
    assert _check(report, "placement") == "PASS"
    assert _check(report, "file_integrity") == "PASS"
    assert _check(report, "review_status") == "REVIEW_REQUIRED"
    assert report.synthetic_fixture is True
    assert report_name == "midnight_quality_report.json"
    assert filenames["mannequin"] == "midnight_mannequin.png"
    assert hashlib.sha256(MANNEQUIN.read_bytes()).hexdigest() == before

    mannequin_rgb = np.asarray(images.mannequin, dtype=np.uint8)
    layer_rgba = np.asarray(images.transparent, dtype=np.uint8)
    opaque = layer_rgba[:, :, 3] == 255
    assert np.array_equal(mannequin_rgb[opaque], layer_rgba[:, :, :3][opaque])
    assert np.array_equal(np.asarray(images.overlay), mannequin_rgb)
    assert layer_rgba[origin[1] + 2, origin[0] + 2, 3] == 255
    assert layer_rgba[0, 0, 3] == 0


def test_drifted_opaque_pixel_fails_the_machine_check() -> None:
    base = Image.new("RGB", (32, 32), (8, 8, 8))
    layer = _patch((32, 32), (8, 8, 10, 10))
    images = composite_layer(base, layer)
    drifted = np.asarray(images.mannequin, dtype=np.uint8).copy()
    drifted[10, 10] = (0, 0, 0)
    placement = BoundingBox(x=4, y=4, width=20, height=20)
    report = evaluate_outputs(
        product_name="sample",
        reference_size=(32, 32),
        original_mannequin=base,
        mannequin_output=Image.fromarray(drifted, mode="RGB"),
        transparent=images.transparent,
        overlay=images.overlay,
        placement=placement,
        mannequin_path=None,
        transparent_path=None,
        overlay_path=None,
    )

    assert _check(report, "opaque_rgb") == "FAIL"
    assert report.machine_status == "FAIL"
    assert report.review_status == "FAIL"
    assert report.visual_status == "REVIEW_REQUIRED"


def test_border_garment_is_clipping_and_a_missed_region_fails_placement() -> None:
    base = Image.new("RGB", (32, 32), (8, 8, 8))
    clipped = _patch((32, 32), (0, 8, 6, 6))
    images = composite_layer(base, clipped)
    report = evaluate_outputs(
        product_name="edge",
        reference_size=(32, 32),
        original_mannequin=base,
        mannequin_output=images.mannequin,
        transparent=images.transparent,
        overlay=images.overlay,
        placement=BoundingBox(x=16, y=16, width=10, height=10),
        mannequin_path=None,
        transparent_path=None,
        overlay_path=None,
    )

    assert _check(report, "clipping") == "FAIL"
    assert _check(report, "placement") == "FAIL"
    assert report.review_status == "FAIL"
