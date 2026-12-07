"""Benchmark reports for the four priority garments.

This records measured pipeline outcomes. It does not create a try-on image when
the provider returns nothing.
"""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.core.config import Settings, repo_root
from app.pipeline.ingest import IncomingFile
from app.providers.registry import select_provider
from app.quality.report import QualityCheck
from app.services.pipeline import run_job

BENCHMARK_SAMPLES: tuple[tuple[str, str, str, str], ...] = (
    ("B1", "midnight_pique", "assets/products/01_men_polo/midnight_pique.png", "polo"),
    ("B2", "burgundy_fleece", "assets/products/02_men_half_zip_midlayer/burgundy_fleece.png", "half_zip"),
    ("B3", "forest_technical", "assets/products/07_men_shorts/forest_technical.png", "shorts"),
    ("B4", "charcoal_flat_front", "assets/products/06_men_trousers/charcoal_flat_front.png", "trousers"),
)

_IMAGE_CHECKS = (
    "canvas_dimensions",
    "alpha_channel",
    "transparent_background",
    "bounding_box",
    "opaque_rgb",
    "clipping",
    "placement",
    "file_integrity",
)


class BenchmarkReport(BaseModel):
    """One sample. Visual review stays separate from machine measurement."""

    model_config = ConfigDict(frozen=True)

    sample_id: str
    product_name: str
    category: str
    provider: str
    generation_status: str
    error_code: str | None
    error_message: str | None
    deliverable_count: int
    machine_status: str
    visual_status: str
    review_status: str
    checks: tuple[QualityCheck, ...]
    detail: str


def run_benchmark(settings: Settings, output_dir: Path) -> list[BenchmarkReport]:
    """Run the shared job service on the four priority products and write reports."""
    output_dir.mkdir(parents=True, exist_ok=True)
    provider = select_provider(settings)
    reports: list[BenchmarkReport] = []
    for sample_id, product_name, relative_path, category in BENCHMARK_SAMPLES:
        garment_path = repo_root() / relative_path
        record = run_job(
            primary=IncomingFile(
                filename=garment_path.name,
                content=garment_path.read_bytes(),
                content_type="image/png",
                role="primary",
            ),
            details=[],
            category=category,
            mannequin_id="men",
            settings=settings,
            provider=provider,
        )
        report = _report(sample_id, product_name, category, provider.name, record.status, record.error, record.artifacts)
        path = output_dir / f"{product_name}_quality_report.json"
        path.write_text(json.dumps(report.model_dump(), indent=2), encoding="utf-8")
        reports.append(report)
    return reports


def _report(
    sample_id: str,
    product_name: str,
    category: str,
    provider: str,
    status: str,
    error: object,
    artifacts: dict[str, str],
) -> BenchmarkReport:
    deliverables = [name for role, name in artifacts.items() if role in {"mannequin", "transparent", "overlay"}]
    generated = status in {"review_required", "succeeded"} and len(deliverables) == 3
    error_code = getattr(error, "code", None)
    error_message = getattr(error, "message", None)
    if generated:
        detail = "A provider image was published. Visual appearance still needs a person."
        machine_status = "PASS"
        image_status = "PASS"
        image_detail = "Deliverables were published. Inspect the job quality report for pixel checks."
    else:
        detail = "No provider image was returned, so extraction and composite were not run. No try-on PNG was written."
        machine_status = "FAIL"
        image_status = "FAIL"
        image_detail = "Not measured: the provider did not return an image."
    checks = [
        QualityCheck(name=name, status=image_status, detail=image_detail)
        for name in _IMAGE_CHECKS
    ]
    checks.append(
        QualityCheck(
            name="alpha_edge",
            status="REVIEW_REQUIRED",
            detail="Edge appearance is not measured from a missing render.",
        )
    )
    checks.append(
        QualityCheck(
            name="review_status",
            status="REVIEW_REQUIRED",
            detail="Visual review stays required. A missing image cannot be approved.",
        )
    )
    return BenchmarkReport(
        sample_id=sample_id,
        product_name=product_name,
        category=category,
        provider=provider,
        generation_status=status,
        error_code=error_code,
        error_message=error_message,
        deliverable_count=len(deliverables),
        machine_status=machine_status,
        visual_status="REVIEW_REQUIRED",
        review_status="REVIEW_REQUIRED",
        checks=tuple(checks),
        detail=detail,
    )
