"""API and CLI tests. The success path uses an injected provider, not a network call."""

import io
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.cli import main
from app.core.config import Settings, repo_root
from app.main import create_app
from app.pipeline.mannequin import analyze_mannequin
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

MANNEQUIN = repo_root() / "assets" / "00_mannequin" / "men_mannequin.png"
REQUIRED_PATHS = (
    "/api/v1/health",
    "/api/v1/mannequins",
    "/api/v1/jobs",
    "/api/v1/jobs/{job_id}",
    "/api/v1/jobs/{job_id}/results",
    "/api/v1/jobs/{job_id}/quality-report",
    "/api/v1/jobs/{job_id}/review",
)


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "storage_dir": tmp_path / "storage",
        "assets_dir": repo_root() / "assets",
        "allow_paid_inference": False,
        "tryon_provider": "none",
        "tryon_budget_usd": 0,
        "fashn_api_key": None,
        "fashn_poll_interval_seconds": 0,
        "fashn_max_polls": 2,
    }
    values.update(overrides)
    return Settings(**values)


def _png(size: tuple[int, int] = (48, 48), colour: tuple[int, int, int] = (20, 40, 90)) -> bytes:
    image = Image.new("RGB", size, colour)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))


def _deliverables(root: Path) -> list[Path]:
    names = ("*_mannequin.png", "*_transparent.png", "*_overlay.png")
    found: list[Path] = []
    for pattern in names:
        found.extend(root.rglob(pattern))
    return found


class ImageFixture:
    """Test provider that returns prepared bytes and does not touch the network."""

    name = "fixture"

    def __init__(self, content: bytes, width: int, height: int) -> None:
        self._content = content
        self._width = width
        self._height = height

    def generate_try_on(self, request: TryOnRequest) -> ProviderJob:
        if not request.garment or not request.mannequin:
            raise ProviderError("invalid_request", "The garment and mannequin images are required.", retryable=False)
        return ProviderJob(provider=self.name, prediction_id="fixture-job", state="completed")

    def check_status(self, job: ProviderJob) -> ProviderStatus:
        return ProviderStatus(provider=self.name, prediction_id=job.prediction_id, state="completed")

    def get_result(self, job: ProviderJob) -> ProviderImage:
        return ProviderImage(
            provider=self.name,
            prediction_id=job.prediction_id,
            content=self._content,
            media_type="image/png",
            width=self._width,
            height=self._height,
            seed=42,
            credits_used=0,
        )

    def estimate_cost(self, request: TryOnRequest) -> CostEstimate:
        del request
        return CostEstimate(provider=self.name, credits=0, usd=0.0, billable=False)

    def get_provider_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider=self.name,
            available=True,
            mannequin_verified=False,
            categories=("tops",),
            supports_seed=True,
            output_size="fixture",
            paid=False,
            detail="Injected test image.",
        )

    def health(self) -> ProviderHealth:
        return ProviderHealth(provider=self.name, available=True, detail="Injected test image.")


def test_openapi_lists_the_required_routes(tmp_path: Path) -> None:
    spec = _client(_settings(tmp_path)).get("/openapi.json")

    assert spec.status_code == 200
    paths = spec.json()["paths"]
    for path in REQUIRED_PATHS:
        assert path in paths


def test_health_and_mannequin_do_not_expose_a_host_path(tmp_path: Path) -> None:
    client = _client(_settings(tmp_path))
    health = client.get("/api/v1/health")
    mannequins = client.get("/api/v1/mannequins")

    assert health.status_code == 200
    assert health.json()["inference"] == "unavailable"
    assert mannequins.json()[0]["width"] == 1122
    assert mannequins.json()[0]["height"] == 1402
    combined = health.text + mannequins.text
    assert str(tmp_path) not in combined
    assert "men_mannequin.png" not in combined


def test_job_history_lists_a_failed_job(tmp_path: Path) -> None:
    client = _client(_settings(tmp_path))
    created = client.post(
        "/api/v1/jobs",
        files={"garment": ("midnight_pique.png", _png(), "image/png")},
        data={"category": "polo", "mannequin_id": "men", "provider": "none"},
    )
    listing = client.get("/api/v1/jobs")

    assert created.status_code == 201
    assert listing.status_code == 200
    assert created.json()["id"] in [item["id"] for item in listing.json()]
    assert str(tmp_path) not in listing.text


def test_corrupt_upload_is_rejected(tmp_path: Path) -> None:
    response = _client(_settings(tmp_path)).post(
        "/api/v1/jobs",
        files={"garment": ("garment.png", b"\x89PNG\r\n\x1a\nbroken", "image/png")},
        data={"category": "polo", "mannequin_id": "men"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "corrupt_image"
    assert _deliverables(tmp_path) == []


def test_unavailable_provider_keeps_results_empty(tmp_path: Path) -> None:
    settings = _settings(tmp_path, tryon_provider="fashn_tryon_max")
    client = _client(settings)
    response = client.post(
        "/api/v1/jobs",
        files={"garment": ("midnight_pique.png", _png(), "image/png")},
        data={"category": "polo", "mannequin_id": "men"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["error"]["code"] == "paid_inference_disabled"
    results = client.get(f"/api/v1/jobs/{body['id']}/results")
    assert results.status_code == 200
    assert results.json()["artifacts"] == []
    assert _deliverables(tmp_path) == []
    review = client.post(f"/api/v1/jobs/{body['id']}/review", json={"status": "PASS", "note": "no"})
    assert review.status_code == 409


def test_canvas_mismatch_publishes_no_mannequin_png(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    app = create_app(settings)
    app.state.provider_override = ImageFixture(_png((32, 32)), 32, 32)
    client = TestClient(app)
    response = client.post(
        "/api/v1/jobs",
        files={"garment": ("midnight_pique.png", _png(), "image/png")},
        data={"category": "polo", "mannequin_id": "men"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert response.json()["error"]["code"] == "canvas_mismatch"
    assert client.get(f"/api/v1/jobs/{response.json()['id']}/results").json()["artifacts"] == []
    assert _deliverables(tmp_path) == []


def test_fixture_provider_publishes_review_required_outputs(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    analysis = analyze_mannequin(settings)
    torso = next(region.box for region in analysis.regions if region.name == "torso")
    render = np.full((1402, 1122, 3), 240, dtype=np.uint8)
    x, y = torso.x + 12, torso.y + 12
    render[y : y + 20, x : x + 28] = (10, 20, 140)
    buffer = io.BytesIO()
    Image.fromarray(render, mode="RGB").save(buffer, format="PNG")

    app = create_app(settings)
    app.state.provider_override = ImageFixture(buffer.getvalue(), 1122, 1402)
    client = TestClient(app)
    response = client.post(
        "/api/v1/jobs",
        files={"garment": ("midnight_pique.png", _png(), "image/png")},
        data={"category": "polo", "mannequin_id": "men"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "review_required"
    assert str(tmp_path) not in response.text
    results = client.get(f"/api/v1/jobs/{body['id']}/results")
    roles = {item["role"] for item in results.json()["artifacts"]}
    assert roles == {"mannequin", "transparent", "overlay", "source", "quality_report"}
    report = client.get(f"/api/v1/jobs/{body['id']}/quality-report")
    assert report.status_code == 200
    assert report.json()["machine_status"] == "PASS"
    assert report.json()["visual_status"] == "REVIEW_REQUIRED"
    assert report.json()["synthetic_fixture"] is True
    downloaded = client.get(f"/api/v1/jobs/{body['id']}/artifacts/transparent")
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"].startswith("image/png")
    with Image.open(io.BytesIO(downloaded.content)) as image:
        assert image.size == (1122, 1402)
        assert image.mode == "RGBA"
    approved = client.post(f"/api/v1/jobs/{body['id']}/review", json={"status": "PASS", "note": "Checked in the test."})
    assert approved.status_code == 200
    assert approved.json()["status"] == "succeeded"
    assert approved.json()["review"]["status"] == "PASS"


def test_cli_generate_fails_closed_without_a_provider(tmp_path: Path, capsys) -> None:
    garment = tmp_path / "midnight_pique.png"
    garment.write_bytes(_png())
    code = main(
        [
            "generate",
            "--garment",
            str(garment),
            "--mannequin",
            str(MANNEQUIN),
            "--category",
            "polo",
            "--provider",
            "none",
            "--output",
            str(tmp_path / "out"),
        ]
    )
    captured = capsys.readouterr()

    assert code == 1
    assert '"status": "failed"' in captured.out
    assert "unavailable" in captured.out
    assert str(tmp_path) not in captured.out
    assert _deliverables(tmp_path / "out") == []
