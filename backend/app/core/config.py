"""Process settings. Secrets stay in the environment and never have a code default."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def repo_root() -> Path:
    """Repository root. This file lives at backend/app/core/config.py."""
    return Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration loaded from the environment and the repo `.env`."""

    model_config = SettingsConfigDict(
        env_file=repo_root() / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    allow_paid_inference: bool = False
    tryon_budget_usd: float = 0.0
    tryon_provider: str = "none"
    fashn_api_key: SecretStr | None = None
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, gt=0)
    min_image_edge: int = Field(default=15, gt=0)
    max_image_edge: int = Field(default=8192, gt=0)
    max_detail_images: int = Field(default=8, ge=0)
    storage_dir: Path = Field(default_factory=lambda: repo_root() / "storage")
    assets_dir: Path = Field(default_factory=lambda: repo_root() / "assets")
    mannequin_relative_path: str = "00_mannequin/men_mannequin.png"
    log_level: str = "INFO"
    fashn_timeout_seconds: float = Field(default=60, gt=0)
    fashn_max_retries: int = Field(default=3, ge=1, le=6)
    fashn_poll_interval_seconds: float = Field(default=3, ge=0)
    fashn_max_polls: int = Field(default=20, ge=1, le=120)

    @field_validator("tryon_provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            return "none"
        return cleaned

    @field_validator("storage_dir", "assets_dir")
    @classmethod
    def resolve_path(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return (repo_root() / value).resolve()

    @property
    def mannequin_path(self) -> Path:
        return self.assets_dir / self.mannequin_relative_path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
