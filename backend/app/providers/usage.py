"""Append-only usage records. Records do not contain images or credentials."""

import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class UsageRecord(BaseModel):
    """One provider outcome."""

    model_config = ConfigDict(frozen=True)

    provider: str
    prediction_id: str | None
    outcome: Literal["submitted", "succeeded", "failed"]
    credits: int | None
    estimated_usd: float
    duration_seconds: float
    error_code: str | None = None


def log_usage(path: Path, record: UsageRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(record.model_dump_json())
        handle.write("\n")


class Stopwatch:
    """Small timer for usage duration."""

    def __init__(self) -> None:
        self._started = time.perf_counter()

    def elapsed(self) -> float:
        return time.perf_counter() - self._started
