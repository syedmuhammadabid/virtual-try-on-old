"""Provider tests use an in-memory HTTP transport. They do not call FASHN or a GPU."""

import base64
import io
import json
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.core.config import Settings
from app.core.health import build_health
from app.providers.base import ProviderJob, TryOnRequest
from app.providers.errors import ProviderError
from app.providers.fashn_tryon_max import FashnTryOnMaxProvider
from app.providers.registry import select_provider
from app.providers.runner import execute_try_on

API_KEY = "test-key-should-stay-out-of-logs"


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "storage_dir": tmp_path / "storage",
        "assets_dir": tmp_path / "assets",
        "allow_paid_inference": False,
        "tryon_budget_usd": 0,
        "tryon_provider": "none",
        "fashn_api_key": API_KEY,
        "fashn_max_retries": 3,
    }
    values.update(overrides)
    return Settings(**values)


def _png() -> bytes:
    image = Image.new("RGB", (8, 6), (9, 8, 7))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _request() -> TryOnRequest:
    content = _png()
    return TryOnRequest(
        garment=content,
        garment_media_type="image/png",
        mannequin=content,
        mannequin_media_type="image/png",
        category="polo",
        resolution="2k",
        generation_mode="balanced",
    )


def _completed_body() -> dict[str, object]:
    encoded = base64.b64encode(_png()).decode("ascii")
    return {
        "id": "pred-1",
        "status": "completed",
        "output": [f"data:image/png;base64,{encoded}"],
        "error": None,
    }


def test_paid_inference_is_refused_before_any_http_call(tmp_path: Path) -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    provider = FashnTryOnMaxProvider(_settings(tmp_path), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as caught:
        provider.generate_try_on(_request())

    assert caught.value.code == "paid_inference_disabled"
    assert called is False
    usage = (tmp_path / "storage" / "usage.jsonl").read_text(encoding="utf-8")
    assert API_KEY not in usage
    assert "paid_inference_disabled" in usage


def test_budget_and_missing_key_block_the_call(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("HTTP was called")

    blocked_budget = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=0),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as budget:
        blocked_budget.generate_try_on(_request())
    assert budget.value.code == "budget_exceeded"

    missing_key = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5, fashn_api_key=None),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as key:
        missing_key.generate_try_on(_request())
    assert key.value.code == "missing_api_key"


def test_mocked_tryon_max_returns_the_transport_bytes_only(tmp_path: Path) -> None:
    status_calls = 0
    expected = _png()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal status_calls
        assert API_KEY == request.headers["authorization"].removeprefix("Bearer ")
        if request.method == "POST" and request.url.path.endswith("/run"):
            body = json.loads(request.content.decode("utf-8"))
            assert body["model_name"] == "tryon-max"
            assert body["inputs"]["seed"] == 42
            assert body["inputs"]["output_format"] == "png"
            return httpx.Response(200, json={"id": "pred-1", "error": None})
        if request.url.path.endswith("/status/pred-1"):
            status_calls += 1
            if status_calls == 1:
                return httpx.Response(200, json={"id": "pred-1", "status": "processing", "error": None})
            return httpx.Response(200, json=_completed_body(), headers={"x-fashn-credits-used": "3"})
        return httpx.Response(404, json={"error": {"name": "missing", "message": "missing"}})

    sleeps: list[float] = []
    provider = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5, tryon_provider="fashn_tryon_max"),
        transport=httpx.MockTransport(handler),
        sleeper=sleeps.append,
    )
    image = execute_try_on(
        provider,
        _request(),
        max_polls=4,
        poll_interval_seconds=0,
        sleeper=sleeps.append,
    )

    assert image.content == expected
    assert image.width == 8
    assert image.height == 6
    assert image.credits_used == 3
    usage = (tmp_path / "storage" / "usage.jsonl").read_text(encoding="utf-8")
    assert API_KEY not in usage
    assert "succeeded" in usage
    assert provider.get_provider_capabilities().mannequin_verified is False


def test_server_error_and_rate_limit_are_retried(tmp_path: Path) -> None:
    attempts = {"run": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["run"] += 1
        if attempts["run"] == 1:
            return httpx.Response(500, json={"error": {"name": "server", "message": "busy"}})
        if attempts["run"] == 2:
            return httpx.Response(429, headers={"retry-after": "0"})
        return httpx.Response(200, json={"id": "pred-2", "error": None})

    sleeps: list[float] = []
    provider = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5),
        transport=httpx.MockTransport(handler),
        sleeper=sleeps.append,
    )
    job = provider.generate_try_on(_request())

    assert job.prediction_id == "pred-2"
    assert sleeps == [1.0, 0.0]


def test_validation_error_and_failed_prediction_return_no_image(tmp_path: Path) -> None:
    def reject(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"error": {"name": "InputValidationError", "message": "bad image"}})

    provider = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5),
        transport=httpx.MockTransport(reject),
    )
    with pytest.raises(ProviderError) as rejected:
        provider.generate_try_on(_request())
    assert rejected.value.code == "provider_rejected"
    assert rejected.value.retryable is False

    def fail_later(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"id": "pred-3", "error": None})
        return httpx.Response(
            200,
            json={
                "id": "pred-3",
                "status": "failed",
                "error": {"name": "ImageLoadError", "message": "could not read the model image"},
            },
        )

    polling = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5),
        transport=httpx.MockTransport(fail_later),
    )
    job = polling.generate_try_on(_request())
    with pytest.raises(ProviderError) as failed:
        polling.check_status(job)
    assert failed.value.code == "provider_failed"
    with pytest.raises(ProviderError):
        polling.get_result(job)


def test_timeout_is_a_structured_error(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    provider = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5, fashn_max_retries=1),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as caught:
        provider.generate_try_on(_request())
    assert caught.value.code == "timeout"
    assert caught.value.retryable is True


def test_cost_table_matches_the_published_tryon_max_rates(tmp_path: Path) -> None:
    provider = FashnTryOnMaxProvider(_settings(tmp_path))
    balanced = provider.estimate_cost(_request())
    quality = provider.estimate_cost(_request().model_copy(update={"resolution": "4k", "generation_mode": "quality", "num_images": 2}))

    assert balanced.credits == 3
    assert balanced.usd == 0.225
    assert quality.credits == 10
    assert quality.usd == 0.75
    assert balanced.billable is True


def test_local_providers_are_unavailable_and_return_no_image(tmp_path: Path) -> None:
    for name in ("none", "fashn_vton_15", "leffa"):
        provider = select_provider(_settings(tmp_path, tryon_provider=name))
        capabilities = provider.get_provider_capabilities()
        assert capabilities.available is False
        assert capabilities.mannequin_verified is False
        with pytest.raises(ProviderError) as caught:
            provider.generate_try_on(_request())
        assert caught.value.code == "unavailable"
        with pytest.raises(ProviderError) as missing_result:
            provider.get_result(ProviderJob(provider=name, prediction_id="not-a-prediction", state="starting"))
        assert missing_result.value.code == "unavailable"

    with pytest.raises(ProviderError) as unknown:
        select_provider(_settings(tmp_path, tryon_provider="some-other-model"))
    assert unknown.value.code == "unknown_provider"


def test_health_reports_the_provider_without_a_network_call(tmp_path: Path) -> None:
    assets = tmp_path / "assets" / "00_mannequin"
    assets.mkdir(parents=True)
    (assets / "men_mannequin.png").write_bytes(b"placeholder")
    report = build_health(_settings(tmp_path, tryon_provider="fashn_vton_15"))

    assert report.provider_available is False
    assert "not loaded" in report.provider_detail
    assert report.inference == "unavailable"


def test_poll_limit_times_out_without_inventing_an_image(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"id": "pred-4", "error": None})
        return httpx.Response(200, json={"id": "pred-4", "status": "processing", "error": None})

    provider = FashnTryOnMaxProvider(
        _settings(tmp_path, allow_paid_inference=True, tryon_budget_usd=5),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as caught:
        execute_try_on(provider, _request(), max_polls=2, poll_interval_seconds=0, sleeper=lambda _seconds: None)
    assert caught.value.code == "timeout"


@pytest.mark.real_inference
def test_real_inference_stays_blocked() -> None:
    pytest.skip("Blocked: paid inference is refused and this machine has no CUDA GPU. No benchmark image was generated.")
