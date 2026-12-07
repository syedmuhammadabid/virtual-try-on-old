"""Stage 1 to 3: validate a run, classify the garment, and lock the mannequin."""

import logging
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.domain.categories import Classification, classify_garment
from app.domain.errors import IngestionError
from app.pipeline.bounds import BoundingBox, foreground_bounds
from app.pipeline.mannequin import MannequinAnalysis, PlacementRegion, analyze_mannequin, select_placement
from app.pipeline.validation import validate_image
from app.storage.local import ArtifactRef, LocalArtifactStore

logger = logging.getLogger(__name__)

Orientation = Literal["portrait", "landscape", "square"]


class IncomingFile(BaseModel):
    """One uploaded file before validation."""

    model_config = ConfigDict(frozen=True)

    filename: str
    content: bytes
    content_type: str | None = None
    role: Literal["primary", "detail"]


class IngestResult(BaseModel):
    """Public ingestion record. It contains artifact keys, not filesystem paths."""

    model_config = ConfigDict(frozen=True)

    job_id: str
    primary: ArtifactRef
    normalized: ArtifactRef
    details: tuple[ArtifactRef, ...]
    width: int
    height: int
    orientation: Orientation
    exif_transposed: bool
    classification: Classification
    bounds: BoundingBox | None
    bounds_low_confidence: bool
    mannequin: MannequinAnalysis
    placement: PlacementRegion
    detail_detection: Literal["not_performed"] = "not_performed"


def ingest_run(
    files: list[IncomingFile],
    category: str | None,
    settings: Settings,
    store: LocalArtifactStore,
    mannequin_id: str = "men",
) -> IngestResult:
    """Validate one primary garment, store the original bytes, and describe placement."""
    primary_files = [item for item in files if item.role == "primary"]
    detail_files = [item for item in files if item.role == "detail"]
    if len(primary_files) != 1:
        raise IngestionError("primary_garment_count", "Exactly one primary garment image is required.")
    if len(detail_files) > settings.max_detail_images:
        raise IngestionError("too_many_details", "Too many detail images were supplied.")

    primary = validate_image(
        primary_files[0].filename,
        primary_files[0].content,
        primary_files[0].content_type,
        settings,
    )
    details = tuple(
        validate_image(item.filename, item.content, item.content_type, settings) for item in detail_files
    )
    classification = classify_garment(category, primary.safe_name)
    bounds = foreground_bounds(primary.normalized_png)
    mannequin = analyze_mannequin(settings, mannequin_id)
    placement = select_placement(mannequin, classification)
    job_id = uuid.uuid4().hex

    primary_ref = store.write_once(job_id, "primary-original", primary.safe_name, primary.original_bytes)
    normalized_ref = store.write_once(job_id, "primary-normalized", "normalized.png", primary.normalized_png)
    detail_refs = tuple(
        store.write_once(job_id, f"detail-{index}-original", item.safe_name, item.original_bytes)
        for index, item in enumerate(details, start=1)
    )
    logger.info(
        "ingested job=%s category=%s confidence=%s bytes=%s",
        job_id,
        classification.category_id or classification.label,
        classification.confidence,
        primary_ref.byte_length,
    )
    return IngestResult(
        job_id=job_id,
        primary=primary_ref,
        normalized=normalized_ref,
        details=detail_refs,
        width=primary.width,
        height=primary.height,
        orientation=_orientation(primary.width, primary.height),
        exif_transposed=primary.exif_transposed,
        classification=classification,
        bounds=bounds,
        bounds_low_confidence=bounds is None,
        mannequin=mannequin,
        placement=placement,
    )


def _orientation(width: int, height: int) -> Orientation:
    if width == height:
        return "square"
    if height > width:
        return "portrait"
    return "landscape"
