"""Process health. This does not claim that a try-on model is available."""

from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.providers.registry import inspect_provider


class HealthReport(BaseModel):
    """Machine-checkable process status."""

    status: Literal["ok", "degraded"]
    storage_writable: bool
    mannequin_present: bool
    paid_inference_enabled: bool
    provider: str
    inference: Literal["unavailable"] = "unavailable"
    detail: str
    provider_available: bool = False
    provider_detail: str = ""
    warnings: list[str] = Field(default_factory=list)


def build_health(settings: Settings) -> HealthReport:
    """Check storage, the locked mannequin file, and the paid-inference lock."""
    warnings: list[str] = []
    storage_writable = _storage_is_writable(settings)
    mannequin_present = settings.mannequin_path.is_file()

    if not mannequin_present:
        warnings.append("Locked mannequin file is missing.")
    if settings.allow_paid_inference:
        warnings.append("Paid inference is enabled. This project decision keeps it off.")
    elif settings.tryon_budget_usd > 0:
        warnings.append("A spend budget is set and will not be used while paid inference is off.")
    provider_health = inspect_provider(settings)
    if not provider_health.available:
        warnings.append(provider_health.detail)

    detail = (
        "Paid inference is disabled. No local model is loaded, so try-on generation is unavailable."
    )
    status: Literal["ok", "degraded"] = "ok"
    if not storage_writable or not mannequin_present:
        status = "degraded"
        detail = "Storage or the locked mannequin is not usable. Try-on generation is unavailable."

    return HealthReport(
        status=status,
        storage_writable=storage_writable,
        mannequin_present=mannequin_present,
        paid_inference_enabled=settings.allow_paid_inference,
        provider=settings.tryon_provider,
        detail=detail,
        warnings=warnings,
        provider_available=provider_health.available,
        provider_detail=provider_health.detail,
    )


def _storage_is_writable(settings: Settings) -> bool:
    try:
        settings.storage_dir.mkdir(parents=True, exist_ok=True)
        probe = settings.storage_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        return False
    return True
