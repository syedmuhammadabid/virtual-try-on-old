"""Poll a provider job. The runner does not create pixels of its own."""

from collections.abc import Callable

from app.providers.base import ProviderImage, TryOnProvider, TryOnRequest
from app.providers.errors import ProviderError


def execute_try_on(
    provider: TryOnProvider,
    request: TryOnRequest,
    *,
    max_polls: int,
    poll_interval_seconds: float,
    sleeper: Callable[[float], None],
) -> ProviderImage:
    """Submit, poll, and return the provider's own image bytes."""
    job = provider.generate_try_on(request)
    for _ in range(max_polls):
        status = provider.check_status(job)
        if status.state == "completed":
            return provider.get_result(job)
        if status.state == "failed":
            raise ProviderError(
                "provider_failed",
                status.error_message or "The provider failed the prediction.",
                retryable=False,
            )
        sleeper(poll_interval_seconds)
    raise ProviderError("timeout", "The provider did not finish before the poll limit.", retryable=True)
