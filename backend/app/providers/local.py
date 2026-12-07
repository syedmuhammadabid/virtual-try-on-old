"""Local model adapters.

Neither model is loaded. Both report unavailable and refuse to return an image.
"""

from app.providers.base import (
    CostEstimate,
    ProviderCapabilities,
    ProviderHealth,
    ProviderImage,
    ProviderJob,
    ProviderStatus,
    TryOnRequest,
)
from app.providers.errors import ProviderError

_REASONS = {
    "none": "No try-on provider is loaded.",
    "fashn_vton_15": (
        "FASHN VTON v1.5 is not loaded. This machine has no usable CUDA runtime, "
        "and the default human parser is licensed for non-commercial research only."
    ),
    "leffa": (
        "Leffa is not loaded. It requires a CUDA GPU, and the published try-on weights "
        "were trained on non-commercial research datasets."
    ),
}


class UnavailableProvider:
    """A named provider that cannot run in this environment."""

    def __init__(self, name: str) -> None:
        if name not in _REASONS:
            raise ProviderError("unknown_provider", "The selected provider is not registered.", retryable=False)
        self.name = name
        self._reason = _REASONS[name]

    def generate_try_on(self, request: TryOnRequest) -> ProviderJob:
        del request
        raise ProviderError("unavailable", self._reason, retryable=False)

    def check_status(self, job: ProviderJob) -> ProviderStatus:
        del job
        raise ProviderError("unavailable", self._reason, retryable=False)

    def get_result(self, job: ProviderJob) -> ProviderImage:
        del job
        raise ProviderError("unavailable", self._reason, retryable=False)

    def estimate_cost(self, request: TryOnRequest) -> CostEstimate:
        del request
        return CostEstimate(provider=self.name, credits=0, usd=0.0, billable=False)

    def get_provider_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider=self.name,
            available=False,
            mannequin_verified=False,
            categories=(),
            supports_seed=False,
            output_size="unavailable",
            paid=False,
            detail=self._reason,
        )

    def health(self) -> ProviderHealth:
        return ProviderHealth(provider=self.name, available=False, detail=self._reason)
