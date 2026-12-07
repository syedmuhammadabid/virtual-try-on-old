"""Health and configuration tests. No network and no model inference."""

import json
from pathlib import Path

from PIL import Image

from app.core.config import Settings, repo_root
from app.core.health import build_health
from app.core.logging import redact


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "storage_dir": tmp_path / "storage",
        "assets_dir": tmp_path / "assets",
        "fashn_api_key": "super-secret-value",
        "allow_paid_inference": False,
        "tryon_budget_usd": 0,
        "tryon_provider": "none",
    }
    values.update(overrides)
    return Settings(**values)


def test_health_is_ok_when_storage_and_mannequin_exist(tmp_path: Path) -> None:
    assets = tmp_path / "assets" / "00_mannequin"
    assets.mkdir(parents=True)
    (assets / "men_mannequin.png").write_bytes(b"not-decoded")
    report = build_health(_settings(tmp_path))

    assert report.status == "ok"
    assert report.storage_writable is True
    assert report.mannequin_present is True
    assert report.paid_inference_enabled is False
    assert report.inference == "unavailable"
    assert "super-secret-value" not in report.model_dump_json()


def test_health_degrades_when_mannequin_is_missing(tmp_path: Path) -> None:
    report = build_health(_settings(tmp_path))

    assert report.status == "degraded"
    assert report.mannequin_present is False
    assert report.storage_writable is True


def test_paid_budget_is_reported_as_unused(tmp_path: Path) -> None:
    assets = tmp_path / "assets" / "00_mannequin"
    assets.mkdir(parents=True)
    (assets / "men_mannequin.png").write_bytes(b"placeholder")
    report = build_health(_settings(tmp_path, tryon_budget_usd=2))

    assert report.paid_inference_enabled is False
    assert any("will not be used" in warning for warning in report.warnings)


def test_redact_hides_secret_fields() -> None:
    cleaned = redact({"fashn_api_key": "super-secret-value", "provider": "none"})

    assert cleaned["fashn_api_key"] == "[redacted]"
    assert cleaned["provider"] == "none"
    assert "super-secret-value" not in json.dumps(cleaned)


def test_locked_mannequin_is_the_confirmed_png() -> None:
    path = repo_root() / "assets" / "00_mannequin" / "men_mannequin.png"
    with Image.open(path) as image:
        assert image.format == "PNG"
        assert image.size == (1122, 1402)
        assert image.mode == "RGB"


def test_image_stack_imports() -> None:
    import cv2
    import numpy as np

    assert hasattr(cv2, "imread")
    array = np.zeros((2, 2, 3), dtype=np.uint8)
    assert array.shape == (2, 2, 3)
