"""Ingestion tests. They use generated images and the supplied assets, never a network call."""

import hashlib
import io
from pathlib import Path

import pytest
from PIL import Image

from app.core.config import Settings, repo_root
from app.domain.categories import catalogue, classify_garment
from app.domain.errors import IngestionError
from app.pipeline.ingest import IncomingFile, ingest_run
from app.pipeline.mannequin import MANNEQUIN_HEIGHT, MANNEQUIN_WIDTH, analyze_mannequin
from app.pipeline.validation import sanitize_filename, validate_image
from app.storage.local import LocalArtifactStore

ASSETS = repo_root() / "assets"
MANNEQUIN = ASSETS / "00_mannequin" / "men_mannequin.png"
POLO = ASSETS / "products" / "01_men_polo" / "midnight_pique.png"


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "storage_dir": tmp_path / "storage",
        "assets_dir": ASSETS,
    }
    values.update(overrides)
    return Settings(**values)


def _png(size: tuple[int, int] = (48, 48), color: tuple[int, int, int] = (20, 40, 90)) -> bytes:
    image = Image.new("RGB", size, (230, 230, 230))
    pixels = image.load()
    assert pixels is not None
    inset = 8
    for y in range(inset, size[1] - inset):
        for x in range(inset, size[0] - inset):
            pixels[x, y] = color
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg_with_orientation() -> bytes:
    image = Image.new("RGB", (40, 20), (12, 80, 40))
    exif = Image.Exif()
    exif[274] = 6
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())
    return buffer.getvalue()


def test_valid_png_and_real_polo_are_accepted(tmp_path: Path) -> None:
    validated = validate_image("midnight_pique.png", POLO.read_bytes(), "image/png", _settings(tmp_path))

    assert validated.media_type == "image/png"
    assert validated.width == 627
    assert validated.height == 627
    assert validated.exif_transposed is False
    assert validated.sha256 == hashlib.sha256(POLO.read_bytes()).hexdigest()


def test_bad_signature_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(IngestionError) as caught:
        validate_image("garment.gif", b"GIF89a" + b"\x00" * 32, "image/gif", _settings(tmp_path))

    assert caught.value.code == "unsupported_format"


def test_corrupt_png_is_rejected(tmp_path: Path) -> None:
    content = b"\x89PNG\r\n\x1a\n" + b"this is not a png payload"
    with pytest.raises(IngestionError) as caught:
        validate_image("broken.png", content, "image/png", _settings(tmp_path))

    assert caught.value.code == "corrupt_image"


def test_oversized_file_is_rejected(tmp_path: Path) -> None:
    content = _png()
    settings = _settings(tmp_path, max_upload_bytes=len(content) - 1)
    with pytest.raises(IngestionError) as caught:
        validate_image("garment.png", content, "image/png", settings)

    assert caught.value.code == "file_too_large"


def test_tiny_and_huge_edges_are_rejected(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with pytest.raises(IngestionError) as small:
        validate_image("small.png", _png((10, 10)), "image/png", settings)
    with pytest.raises(IngestionError) as large:
        validate_image("large.png", _png((settings.max_image_edge + 1, 32)), "image/png", settings)

    assert small.value.code == "image_too_small"
    assert large.value.code == "image_too_large"


def test_declared_type_and_extension_must_match_signature(tmp_path: Path) -> None:
    content = _png()
    settings = _settings(tmp_path)
    with pytest.raises(IngestionError) as media:
        validate_image("garment.png", content, "image/jpeg", settings)
    with pytest.raises(IngestionError) as extension:
        validate_image("garment.jpg", content, "image/png", settings)

    assert media.value.code == "media_type_mismatch"
    assert extension.value.code == "extension_mismatch"


def test_exif_orientation_is_normalized_without_changing_original_bytes(tmp_path: Path) -> None:
    original = _jpeg_with_orientation()
    validated = validate_image("turned.jpg", original, "image/jpeg", _settings(tmp_path))

    assert validated.original_bytes == original
    assert validated.exif_transposed is True
    assert (validated.width, validated.height) == (20, 40)
    with Image.open(io.BytesIO(validated.normalized_png)) as normalized:
        assert normalized.size == (20, 40)


def test_filename_traversal_is_reduced_to_one_safe_segment() -> None:
    assert sanitize_filename(r"..\..\assets\00_mannequin\men_mannequin.png", "png") == "men_mannequin.png"
    assert sanitize_filename("../secret.png", "png") == "secret.png"
    assert ".." not in sanitize_filename("..\x00..\n:evil?.png", "png")


def test_store_rejects_escaping_job_ids_and_names(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path)
    with pytest.raises(IngestionError) as job:
        store.write_once("../escape", "primary-original", "garment.png", b"png")
    with pytest.raises(IngestionError) as name:
        store.write_once("a" * 32, "primary-original", "..\\secret.png", b"png")

    assert job.value.code == "invalid_job"
    assert name.value.code == "path_traversal"
    assert list(tmp_path.rglob("*")) == []


def test_ingest_stores_original_once_and_leaves_assets_unchanged(tmp_path: Path) -> None:
    before = hashlib.sha256(POLO.read_bytes()).hexdigest()
    mannequin_before = hashlib.sha256(MANNEQUIN.read_bytes()).hexdigest()
    settings = _settings(tmp_path)
    store = LocalArtifactStore(settings.storage_dir)
    result = ingest_run(
        [
            IncomingFile(filename="../../midnight_pique.png", content=POLO.read_bytes(), content_type="image/png", role="primary"),
            IncomingFile(filename="collar.png", content=_png(), content_type="image/png", role="detail"),
        ],
        category="polo",
        settings=settings,
        store=store,
    )

    stored = store.read(result.primary.key)
    assert stored == POLO.read_bytes()
    assert result.primary.sha256 == before
    assert ".." not in result.primary.key
    assert Path(result.primary.key).is_absolute() is False
    assert len(result.details) == 1
    assert result.classification.category_id == "polo"
    assert result.classification.low_confidence is False
    assert result.bounds is not None
    assert result.bounds.x > 0
    assert result.bounds.y > 0
    assert result.placement.name == "torso"
    assert hashlib.sha256(POLO.read_bytes()).hexdigest() == before
    assert hashlib.sha256(MANNEQUIN.read_bytes()).hexdigest() == mannequin_before

    with pytest.raises(IngestionError) as caught:
        store.write_once(result.job_id, "primary-original", result.primary.key.split("/")[-1], stored)
    assert caught.value.code == "already_stored"


def test_exactly_one_primary_is_required(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    store = LocalArtifactStore(settings.storage_dir)
    detail = IncomingFile(filename="detail.png", content=_png(), content_type="image/png", role="detail")
    primary = IncomingFile(filename="garment.png", content=_png(), content_type="image/png", role="primary")

    with pytest.raises(IngestionError) as missing:
        ingest_run([detail], category="polo", settings=settings, store=store)
    with pytest.raises(IngestionError) as doubled:
        ingest_run([primary, primary], category="polo", settings=settings, store=store)

    assert missing.value.code == "primary_garment_count"
    assert doubled.value.code == "primary_garment_count"


def test_unknown_category_is_low_confidence_and_not_an_error() -> None:
    classification = classify_garment("spacesuit", "garment.png")

    assert classification.low_confidence is True
    assert classification.category_id is None


def test_catalogue_covers_the_eleven_supplied_folders() -> None:
    folders = {item.folder for item in catalogue()}

    assert len(folders) == 11
    for category_id in (
        "polo",
        "half_zip",
        "hoodie",
        "cargo",
        "jogger",
        "trousers",
        "shorts",
        "belt",
        "socks",
        "cap",
        "beanie",
    ):
        classified = classify_garment(category_id, "garment.png")
        assert classified.confidence == "high"
        assert classified.low_confidence is False

    family_only = classify_garment("tops", "garment.png")
    assert family_only.family == "tops"
    assert family_only.low_confidence is True


def test_locked_mannequin_dimensions_and_regions(tmp_path: Path) -> None:
    analysis = analyze_mannequin(_settings(tmp_path))
    canvas = analysis.body_box

    assert analysis.width == MANNEQUIN_WIDTH == 1122
    assert analysis.height == MANNEQUIN_HEIGHT == 1402
    assert analysis.mode == "RGB"
    assert canvas.width < analysis.width
    assert canvas.height < analysis.height
    names = [region.name for region in analysis.regions]
    assert names == ["head", "torso", "hips", "legs", "feet"]
    for region in analysis.regions:
        assert region.confidence == "low"
        assert region.box.x >= 0
        assert region.box.y >= 0
        assert region.box.x + region.box.width <= analysis.width
        assert region.box.y + region.box.height <= analysis.height
        assert canvas.contains(region.box)
