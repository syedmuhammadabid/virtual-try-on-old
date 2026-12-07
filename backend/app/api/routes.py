"""Versioned HTTP routes. Responses do not include host paths."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.health import HealthReport, build_health
from app.domain.errors import IngestionError
from app.domain.jobs import ArtifactLink, JobView
from app.pipeline.ingest import IncomingFile
from app.pipeline.mannequin import MANNEQUIN_HEIGHT, MANNEQUIN_WIDTH
from app.providers.base import TryOnProvider
from app.providers.errors import ProviderError
from app.providers.registry import select_provider
from app.services.pipeline import DELIVERABLE_ROLES, apply_review, artifact_file, list_jobs, load_job, run_job

router = APIRouter(prefix="/api/v1")

_ERROR_STATUS = {
    "job_not_found": 404,
    "artifact_not_found": 404,
    "review_not_allowed": 409,
}


class ErrorResponse(BaseModel):
    """Structured error body."""

    code: str
    message: str
    details: list[dict[str, str]] = Field(default_factory=list)


class MannequinInfo(BaseModel):
    """Registered mannequin. The file location stays on the server."""

    id: str
    label: str
    width: int
    height: int
    available: bool


class ReviewBody(BaseModel):
    """Human review of an existing deliverable."""

    status: Literal["PASS", "FAIL", "REVIEW_REQUIRED"]
    note: str = Field(default="", max_length=500)


class ResultList(BaseModel):
    """Download links for one job."""

    id: str
    artifacts: list[ArtifactLink]


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def resolve_provider(settings: Settings, request: Request, provider_name: str | None) -> TryOnProvider:
    """Use a test override when one is installed. Otherwise use the requested provider."""
    override = getattr(request.app.state, "provider_override", None)
    if override is not None:
        return override
    active = settings.model_copy(update={"tryon_provider": provider_name}) if provider_name else settings
    return select_provider(active)


def error_response(status_code: int, code: str, message: str, details: list[dict[str, str]] | None = None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, details=details or [])
    return JSONResponse(status_code=status_code, content=body.model_dump())


@router.get("/health", response_model=HealthReport)
def health(settings: Annotated[Settings, Depends(get_settings_dep)]) -> HealthReport:
    return build_health(settings)


@router.get("/mannequins", response_model=list[MannequinInfo])
def mannequins(settings: Annotated[Settings, Depends(get_settings_dep)]) -> list[MannequinInfo]:
    return [
        MannequinInfo(
            id="men",
            label="Men",
            width=MANNEQUIN_WIDTH,
            height=MANNEQUIN_HEIGHT,
            available=settings.mannequin_path.is_file(),
        )
    ]


@router.get("/jobs", response_model=list[JobView])
def job_history(settings: Annotated[Settings, Depends(get_settings_dep)]) -> list[JobView]:
    return [_view(record) for record in list_jobs(settings)]


@router.post("/jobs", response_model=JobView, status_code=201)
def create_job(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    garment: Annotated[UploadFile, File()],
    mannequin_id: Annotated[str, Form()] = "men",
    category: Annotated[str | None, Form()] = None,
    provider: Annotated[str | None, Form()] = None,
    details: Annotated[list[UploadFile] | None, File()] = None,
) -> JobView:
    primary = IncomingFile(
        filename=garment.filename or "garment.png",
        content=_read_limited(garment, settings),
        content_type=garment.content_type,
        role="primary",
    )
    detail_files = [
        IncomingFile(
            filename=item.filename or "detail.png",
            content=_read_limited(item, settings),
            content_type=item.content_type,
            role="detail",
        )
        for item in details or []
        if item.filename or item.size
    ]
    record = run_job(
        primary=primary,
        details=detail_files,
        category=category,
        mannequin_id=mannequin_id,
        settings=settings,
        provider=resolve_provider(settings, request, provider),
    )
    return _view(record)


@router.get("/jobs/{job_id}", response_model=JobView)
def get_job(job_id: str, settings: Annotated[Settings, Depends(get_settings_dep)]) -> JobView:
    return _view(load_job(settings, job_id))


@router.get("/jobs/{job_id}/results", response_model=ResultList)
def job_results(job_id: str, settings: Annotated[Settings, Depends(get_settings_dep)]) -> ResultList:
    record = load_job(settings, job_id)
    artifacts = [
        ArtifactLink(role=role, filename=filename, url=f"/api/v1/jobs/{record.id}/artifacts/{role}")
        for role, filename in record.artifacts.items()
        if role in DELIVERABLE_ROLES
    ]
    return ResultList(id=record.id, artifacts=artifacts)


@router.get("/jobs/{job_id}/quality-report")
def quality_report(job_id: str, settings: Annotated[Settings, Depends(get_settings_dep)]) -> JSONResponse:
    record = load_job(settings, job_id)
    path = artifact_file(settings, record, "quality_report")
    return JSONResponse(content=_read_json(path))


@router.get("/jobs/{job_id}/artifacts/{role}")
def download_artifact(job_id: str, role: str, settings: Annotated[Settings, Depends(get_settings_dep)]) -> FileResponse:
    record = load_job(settings, job_id)
    path = artifact_file(settings, record, role)
    media = "application/json" if role == "quality_report" else "image/png"
    return FileResponse(path, media_type=media, filename=path.name)


@router.post("/jobs/{job_id}/review", response_model=JobView)
def review_job(
    job_id: str,
    body: ReviewBody,
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> JobView:
    updated = apply_review(settings, job_id, body.status, body.note)
    return _view(updated)


def install_error_handlers(app: object) -> None:
    """Register handlers on the FastAPI application."""
    from fastapi import FastAPI
    from fastapi.exceptions import RequestValidationError

    if not isinstance(app, FastAPI):
        return

    @app.exception_handler(IngestionError)
    def handle_ingestion(_request: Request, exc: IngestionError) -> JSONResponse:
        return error_response(_ERROR_STATUS.get(exc.code, 422), exc.code, exc.message)

    @app.exception_handler(ProviderError)
    def handle_provider(_request: Request, exc: ProviderError) -> JSONResponse:
        return error_response(502, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    def handle_validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"loc": ".".join(str(part) for part in error["loc"]), "msg": error["msg"]} for error in exc.errors()]
        return error_response(422, "request_invalid", "The request is not valid.", details)


def _view(record: object) -> JobView:
    from app.domain.jobs import JobRecord

    if not isinstance(record, JobRecord):
        raise IngestionError("job_not_found", "The job was not found.")
    return JobView(
        id=record.id,
        status=record.status,
        provider=record.provider,
        mannequin_id=record.mannequin_id,
        category=record.category,
        product_name=record.product_name,
        error=record.error,
        review=record.review,
    )


def _read_limited(upload: UploadFile, settings: Settings) -> bytes:
    content = upload.file.read(settings.max_upload_bytes + 1)
    if isinstance(content, str):
        raise IngestionError("corrupt_image", "The uploaded file could not be read.")
    return content


def _read_json(path: object) -> object:
    import json
    from pathlib import Path

    if not isinstance(path, Path):
        raise IngestionError("artifact_not_found", "The artifact is not available.")
    return json.loads(path.read_text(encoding="utf-8"))
