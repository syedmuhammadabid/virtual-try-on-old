"""Extraction tests use drawn fixtures. They are not try-on renders."""

import io

import numpy as np
from PIL import Image

from app.pipeline.extraction import extract_garment, garment_alpha, refine_edges, refine_mask

BACKGROUND = (240, 240, 240)
GARMENT = (10, 20, 140)
WIDTH = 80
HEIGHT = 80
HOLE = (36, 36, 48, 48)


def _fixture() -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    pixels = image.load()
    assert pixels is not None
    for y in range(16, 64):
        for x in range(16, 64):
            pixels[x, y] = GARMENT
    for y in range(HOLE[1], HOLE[3]):
        for x in range(HOLE[0], HOLE[2]):
            pixels[x, y] = BACKGROUND
    for y in range(28, 36):
        pixels[64, y] = (230, 240, 240)
    for y in range(4, 6):
        for x in range(4, 6):
            pixels[x, y] = GARMENT
    return image


def _alpha(result_png: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(result_png)) as image:
        image.load()
        array = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    return array[:, :, 3]


def test_extracted_layer_is_rgba_and_keeps_opaque_rgb() -> None:
    source = _fixture()
    result = extract_garment(source, min_component_area=8)

    assert result.mode == "RGBA"
    assert result.width == WIDTH
    assert result.height == HEIGHT
    assert result.transparent_pixels > 0
    assert result.opaque_pixels > 0
    assert result.opaque_rgb_match is True
    assert result.machine_status == "PASS"
    assert result.edge_inspection == "REVIEW_REQUIRED"
    assert result.visual_status == "REVIEW_REQUIRED"
    assert result.review_status == "REVIEW_REQUIRED"

    with Image.open(io.BytesIO(result.png_bytes)) as extracted:
        extracted.load()
        array = np.asarray(extracted.convert("RGBA"), dtype=np.uint8)
    source_rgb = np.asarray(source, dtype=np.uint8)
    opaque = array[:, :, 3] == 255
    assert np.array_equal(array[:, :, :3][opaque], source_rgb[opaque])
    assert array[0, 0, 3] == 0
    assert array[20, 20, 3] == 255


def test_interior_opening_stays_transparent() -> None:
    result = extract_garment(_fixture(), min_component_area=8)
    alpha = _alpha(result.png_bytes)

    opening = alpha[HOLE[1] : HOLE[3], HOLE[0] : HOLE[2]]
    assert np.count_nonzero(opening) == 0
    assert alpha[20, 20] == 255


def test_small_residue_is_removed_and_soft_edge_remains() -> None:
    source = _fixture()
    alpha = refine_edges(refine_mask(garment_alpha(np.asarray(source, dtype=np.uint8)), min_component_area=8))

    assert np.count_nonzero(alpha[4:6, 4:6]) == 0
    soft = int(alpha[30, 64])
    assert 0 < soft < 255
    assert alpha[30, 63] == 255


def test_refine_mask_does_not_fill_holes() -> None:
    alpha = np.zeros((30, 30), dtype=np.uint8)
    alpha[5:25, 5:25] = 255
    alpha[12:18, 12:18] = 0

    refined = refine_mask(alpha, min_component_area=10)

    assert refined[8, 8] == 255
    assert np.count_nonzero(refined[12:18, 12:18]) == 0


def test_blank_image_fails_machine_checks_and_is_not_a_visual_pass() -> None:
    result = extract_garment(Image.new("RGB", (32, 32), BACKGROUND))

    assert result.machine_status == "FAIL"
    assert result.review_status == "FAIL"
    assert result.edge_inspection == "REVIEW_REQUIRED"
    assert result.opaque_pixels == 0
    assert result.mode == "RGBA"
