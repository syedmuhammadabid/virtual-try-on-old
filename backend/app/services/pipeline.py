"""Shared try-on run used by the API and the CLI.

An unavailable provider fails the job. It does not publish a mannequin PNG.
"""

import io
import json
import logging
import time
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
from app.domain.errors import IngestionError
from app.domain.jobs import HumanReview, JobError, JobRecord, ReviewStatus
from app.pipeline.composite import composite_layer, product_slug, safe_output_path, write_composite
from app.pipeline.extraction import extract_garment
from app.pipeline.ingest import IncomingFile, ingest_run
from app.pipeline.mannequin import select_placement
from app.providers.base import TryOnProvider, TryOnRequest
from app.providers.errors import ProviderError
from app.providers.runner import execute_try_on
from app.quality.report import evaluate_outputs, write_quality_report
from app.storage.local import LocalArtifactStore

logger = logging.getLogger(__name__)

DELIVERABLE_ROLES = ("mannequin", "transparent", "overlay", "source", "quality_report")


def run_job(
    *,
    primary: IncomingFile,
    details: list[IncomingFile],
    category: str | None,
    mannequin_id: str,
    settings: Settings,
    provider: TryOnProvider,
) -> JobRecord:
    """Ingest, call the provider, and publish deliverables only after a real image is returned."""
    ingested = ingest_run(
        [primary, *details],
        category,
        settings,
        LocalArtifactStore(settings.storage_dir),
        mannequin_id,
    )
    product_name = product_slug(Path(ingested.primary.key).stem)
    record = JobRecord(
        id=ingested.job_id,
        status="failed",
        provider=provider.name,
        mannequin_id=mannequin_id,
        category=ingested.classification.category_id or ingested.classification.label,
        product_name=product_name,
    )
    _save(settings, record)
    try:
        rendered = execute_try_on(
            provider,
            TryOnRequest(
                garment=primary.content,
                garment_media_type=_media_type(primary),
                mannequin=_mannequin_bytes(settings),
                mannequin_media_type="image/png",
                category=category,
            ),
            max_polls=settings.fashn_max_polls,
            poll_interval_seconds=settings.fashn_poll_interval_seconds,
            sleeper=time.sleep,
        )
        record = _publish(settings, record, ingested, rendered.content, provider.name == "fixture")
    except ProviderError as exc:
        logger.info("job=%s provider_error=%s", record.id, exc.code)
        record = record.model_copy(
            update={"status": "failed", "error": JobError(code=exc.code, message=exc.message), "artifacts": {}}
        )
    except IngestionError as exc:
        logger.info("job=%s ingestion_error=%s", record.id, exc.code)
        record = record.model_copy(
            update={"status": "failed", "error": JobError(code=exc.code, message=exc.message), "artifacts": {}}
        )
    _save(settings, record)
    return record


def list_jobs(settings: Settings) -> list[JobRecord]:
    """Return saved jobs, newest first. Entries outside the jobs directory are ignored."""
    root = (settings.storage_dir / "jobs").resolve()
    if not root.is_dir():
        return []
    found: list[tuple[float, JobRecord]] = []
    for path in root.glob("*/job.json"):
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            continue
        found.append((resolved.stat().st_mtime, JobRecord.model_validate_json(resolved.read_text(encoding="utf-8"))))
    found.sort(key=lambda item: item[0], reverse=True)
    return [record for _mtime, record in found]


def load_job(settings: Settings, job_id: str) -> JobRecord:
    path = _job_path(settings, job_id)
    if not path.is_file():
        raise IngestionError("job_not_found", "The job was not found.")
    return JobRecord.model_validate_json(path.read_text(encoding="utf-8"))


def apply_review(settings: Settings, job_id: str, status: ReviewStatus, note: str) -> JobRecord:
    """Record a human review. A failed generation cannot be approved."""
    record = load_job(settings, job_id)
    if not record.artifacts:
        raise IngestionError("review_not_allowed", "A failed job has no deliverables to review.")
    if status == "PASS":
        next_status = "succeeded"
    elif status == "FAIL":
        next_status = "failed"
    else:
        next_status = "review_required"
    updated = record.model_copy(
        update={"status": next_status, "review": HumanReview(status=status, note=note.strip())}
    )
    _save(settings, updated)
    return updated


def artifact_file(settings: Settings, record: JobRecord, role: str) -> Path:
    """Resolve a published artifact and reject paths outside the job directory."""
    if role not in DELIVERABLE_ROLES or role not in record.artifacts:
        raise IngestionError("artifact_not_found", "The artifact is not available.")
    filename = Path(record.artifacts[role]).name
    root = _job_dir(settings, record.id).resolve()
    candidate = (root / filename).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise IngestionError("artifact_not_found", "The artifact is not available.")
    return candidate


def _publish(settings: Settings, record: JobRecord, ingested, content: bytes, synthetic: bool) -> JobRecord:
    job_dir = _job_dir(settings, record.id)
    try:
        with Image.open(io.BytesIO(content)) as rendered:
            rendered.load()
            render = rendered.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ProviderError("invalid_result", "The provider result was not an image.", retryable=False) from exc

    with Image.open(settings.mannequin_path) as mannequin_file:
        mannequin_file.load()
        mannequin = mannequin_file.convert("RGB")
    if render.size != mannequin.size:
        return record.model_copy(
            update={
                "status": "failed",
                "error": JobError(
                    code="canvas_mismatch",
                    message="The provider image does not match the mannequin canvas, so no deliverable was published.",
                ),
                "artifacts": {},
            }
        )

    extracted = extract_garment(render)
    if extracted.machine_status != "PASS":
        return record.model_copy(
            update={
                "status": "failed",
                "error": JobError(code="extraction_failed", message="The garment layer failed machine checks."),
                "artifacts": {},
            }
        )
    with Image.open(io.BytesIO(extracted.png_bytes)) as layer_file:
        layer_file.load()
        layer = layer_file.convert("RGBA")
    images = composite_layer(mannequin, layer)
    filenames = write_composite(images, job_dir, record.product_name)
    placement = select_placement(ingested.mannequin, ingested.classification)
    report = evaluate_outputs(
        product_name=record.product_name,
        reference_size=mannequin.size,
        original_mannequin=mannequin,
        mannequin_output=images.mannequin,
        transparent=images.transparent,
        overlay=images.overlay,
        placement=placement.box,
        mannequin_path=job_dir / filenames["mannequin"],
        transparent_path=job_dir / filenames["transparent"],
        overlay_path=job_dir / filenames["overlay"],
        source_filename=filenames["source"],
        synthetic_fixture=synthetic,
    )
    report_name = f"{record.product_name}_quality_report.json"
    write_quality_report(report, job_dir, report_name)
    status = "review_required" if report.machine_status == "PASS" else "failed"
    error = None if status == "review_required" else JobError(code="quality_failed", message="Machine quality checks failed.")
    return record.model_copy(
        update={"status": status, "error": error, "artifacts": {**filenames, "quality_report": report_name}}
    )


def _save(settings: Settings, record: JobRecord) -> None:
    path = _job_path(settings, record.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record.model_dump(), indent=2), encoding="utf-8")


def _job_dir(settings: Settings, job_id: str) -> Path:
    return safe_output_path(settings.storage_dir / "jobs", job_id)


def _job_path(settings: Settings, job_id: str) -> Path:
    return _job_dir(settings, job_id) / "job.json"


def _mannequin_bytes(settings: Settings) -> bytes:
    path = settings.mannequin_path
    if not path.is_file():
        raise IngestionError("missing_mannequin", "The locked mannequin file is missing.")
    return path.read_bytes()


def _media_type(primary: IncomingFile) -> str:
    if primary.content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return "image/jpeg"
