"""Shared provider contract. Adapters must not invent an image when they cannot run."""

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

JobState = Literal["starting", "in_queue", "processing", "completed", "failed"]


class TryOnRequest(BaseModel):
    """Inputs for one try-on. Image bytes stay out of logs."""

    model_config = ConfigDict(frozen=True)

    garment: bytes
    garment_media_type: Literal["image/png", "image/jpeg"]
    mannequin: bytes
    mannequin_media_type: Literal["image/png", "image/jpeg"]
    category: str | None = None
    seed: int = 42
    resolution: Literal["1k", "2k", "4k"] = "2k"
    generation_mode: Literal["fast", "balanced", "quality"] = "balanced"
    num_images: int = Field(default=1, ge=1, le=4)


class ProviderJob(BaseModel):
    """An accepted provider prediction. It is not an image."""

    model_config = ConfigDict(frozen=True)

    provider: str
    prediction_id: str
    state: JobState


class ProviderStatus(BaseModel):
    """One poll of a prediction."""

    model_config = ConfigDict(frozen=True)

    provider: str
    prediction_id: str
    state: JobState
    output_locator: str | None = None
    credits_used: int | None = None
    error_message: str | None = None


class ProviderImage(BaseModel):
    """Bytes returned by a provider. Callers still have to composite them."""

    model_config = ConfigDict(frozen=True)

    provider: str
    prediction_id: str
    content: bytes
    media_type: str
    width: int
    height: int
    seed: int | None
    credits_used: int | None


class CostEstimate(BaseModel):
    """A local price estimate. Estimating does not call the provider."""

    model_config = ConfigDict(frozen=True)

    provider: str
    credits: int
    usd: float
    billable: bool


class ProviderCapabilities(BaseModel):
    """What the adapter is willing to claim. Mannequin support stays false until a real run."""

    model_config = ConfigDict(frozen=True)

    provider: str
    available: bool
    mannequin_verified: bool
    categories: tuple[str, ...]
    supports_seed: bool
    output_size: str
    paid: bool
    detail: str


class ProviderHealth(BaseModel):
    """Local readiness. This does not send a network request."""

    model_config = ConfigDict(frozen=True)

    provider: str
    available: bool
    detail: str


class TryOnProvider(Protocol):
    """Common try-on operations. Every adapter implements the same methods."""

    name: str

    def generate_try_on(self, request: TryOnRequest) -> ProviderJob:
        """Submit a prediction. An unavailable adapter raises and returns nothing."""

    def check_status(self, job: ProviderJob) -> ProviderStatus:
        """Read one prediction state."""

    def get_result(self, job: ProviderJob) -> ProviderImage:
        """Download a completed prediction. This never synthesizes pixels."""

    def estimate_cost(self, request: TryOnRequest) -> CostEstimate:
        """Estimate price from the published rate card."""

    def get_provider_capabilities(self) -> ProviderCapabilities:
        """Describe support that has actually been established."""

    def health(self) -> ProviderHealth:
        """Report whether a call is allowed from this process."""
