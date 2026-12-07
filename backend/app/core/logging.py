"""Logging helpers. Secret-bearing fields are redacted before they are logged."""

import logging
import re
from collections.abc import Mapping
from typing import Any

_SECRET_KEY = re.compile(r"(key|token|secret|authorization|password)", re.IGNORECASE)


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def redact(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy with secret-like keys replaced."""
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        if _SECRET_KEY.search(key):
            cleaned[key] = "[redacted]"
        elif isinstance(value, Mapping):
            cleaned[key] = redact(value)
        else:
            cleaned[key] = value
    return cleaned
