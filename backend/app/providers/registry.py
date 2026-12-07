"""Select a provider from configuration. There is no silent fallback."""

from app.core.config import Settings
from app.providers.base import ProviderHealth, TryOnProvider
from app.providers.errors import ProviderError
from app.providers.fashn_tryon_max import FashnTryOnMaxProvider
from app.providers.local import UnavailableProvider

_LOCAL = {"none", "fashn_vton_15", "leffa"}


def select_provider(settings: Settings) -> TryOnProvider:
    """Return the configured adapter. An unknown name is an error, not another model."""
    name = settings.tryon_provider
    if name == "fashn_tryon_max":
        return FashnTryOnMaxProvider(settings)
    if name in _LOCAL:
        return UnavailableProvider(name)
    raise ProviderError("unknown_provider", "The selected provider is not registered.", retryable=False)


def inspect_provider(settings: Settings) -> ProviderHealth:
    """Health without a network call."""
    return select_provider(settings).health()
