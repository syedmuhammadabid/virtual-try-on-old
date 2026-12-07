"""FASHN Try-On Max adapter.

The HTTP contract follows the published /v1/run and /v1/status API.
This adapter refuses to call the network while paid inference is disabled.
"""

import base64
import io
import time
from collections.abc import Callable
from typing import Any

import httpx
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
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
from app.providers.usage import Stopwatch, UsageRecord, log_usage

_CREDIT_USD = 0.075
_CREDITS: dict[tuple[str, str], int] = {
    ("fast", "1k"): 1,
    ("balanced", "1k"): 2,
    ("quality", "1k"): 3,
    ("fast", "2k"): 2,
    ("balanced", "2k"): 3,
    ("quality", "2k"): 4,
    ("fast", "4k"): 3,
    ("balanced", "4k"): 4,
    ("quality", "4k"): 5,
}
_RETRYABLE_STATUS = {500, 502, 503, 504}


class FashnTryOnMaxProvider:
    """Hosted Try-On Max client. Mannequin support is not claimed."""

    name = "fashn_tryon_max"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._transport = transport
        self._sleeper = sleeper

    def generate_try_on(self, request: TryOnRequest) -> ProviderJob:
        timer = Stopwatch()
        estimate = self.estimate_cost(request)
        try:
            self._ensure_call_allowed(request, estimate)
            response = self._send(
                "POST",
                "/run",
                json={
                    "model_name": "tryon-max",
                    "inputs": {
                        "product_image": _data_uri(request.garment, request.garment_media_type),
                        "model_image": _data_uri(request.mannequin, request.mannequin_media_type),
                        "resolution": request.resolution,
                        "generation_mode": request.generation_mode,
                        "seed": request.seed,
                        "num_images": request.num_images,
                        "output_format": "png",
                        "return_base64": True,
                    },
                },
            )
            payload = _json_object(response)
            if payload.get("error"):
                raise ProviderError("provider_rejected", _error_text(payload), retryable=False)
            prediction_id = payload.get("id")
            if not isinstance(prediction_id, str) or not prediction_id:
                raise ProviderError("invalid_result", "The provider did not return a prediction id.", retryable=False)
            job = ProviderJob(provider=self.name, prediction_id=prediction_id, state="starting")
        except ProviderError as exc:
            self._record(timer, estimate.usd, "failed", None, None, exc.code)
            raise
        self._record(timer, estimate.usd, "submitted", job.prediction_id, None, None)
        return job

    def check_status(self, job: ProviderJob) -> ProviderStatus:
        self._ensure_identity(job)
        response = self._send("GET", f"/status/{job.prediction_id}")
        payload = _json_object(response)
        state = payload.get("status")
        if state not in {"starting", "in_queue", "processing", "completed", "failed"}:
            raise ProviderError("invalid_result", "The provider returned an unknown status.", retryable=False)
        credits = _credits_header(response)
        error_message = _error_text(payload) if payload.get("error") else None
        locator = _output_locator(payload) if state == "completed" else None
        if state == "failed":
            self._record(Stopwatch(), 0.0, "failed", job.prediction_id, credits, "provider_failed")
            raise ProviderError(
                "provider_failed",
                error_message or "The provider failed the prediction.",
                retryable=False,
            )
        return ProviderStatus(
            provider=self.name,
            prediction_id=job.prediction_id,
            state=state,
            output_locator=locator,
            credits_used=credits,
            error_message=error_message,
        )

    def get_result(self, job: ProviderJob) -> ProviderImage:
        timer = Stopwatch()
        status = self.check_status(job)
        if status.state != "completed" or not status.output_locator:
            raise ProviderError("not_ready", "The provider result is not ready.", retryable=True)
        content = self._read_output(status.output_locator)
        width, height = _image_size(content)
        charged = round((status.credits_used or 0) * _CREDIT_USD, 4)
        image = ProviderImage(
            provider=self.name,
            prediction_id=job.prediction_id,
            content=content,
            media_type="image/png",
            width=width,
            height=height,
            seed=None,
            credits_used=status.credits_used,
        )
        self._record(timer, charged, "succeeded", job.prediction_id, status.credits_used, None)
        return image

    def estimate_cost(self, request: TryOnRequest) -> CostEstimate:
        credits = _CREDITS[(request.generation_mode, request.resolution)] * request.num_images
        return CostEstimate(
            provider=self.name,
            credits=credits,
            usd=round(credits * _CREDIT_USD, 4),
            billable=True,
        )

    def get_provider_capabilities(self) -> ProviderCapabilities:
        health = self.health()
        return ProviderCapabilities(
            provider=self.name,
            available=health.available,
            mannequin_verified=False,
            categories=("tops", "bottoms", "accessory"),
            supports_seed=True,
            output_size="resolution tier 1k, 2k, or 4k; not the mannequin canvas",
            paid=True,
            detail=health.detail + " Mannequin support has not been verified.",
        )

    def health(self) -> ProviderHealth:
        if not self._settings.allow_paid_inference:
            return ProviderHealth(
                provider=self.name,
                available=False,
                detail="Paid inference is disabled.",
            )
        if _secret(self._settings) is None:
            return ProviderHealth(provider=self.name, available=False, detail="The FASHN API key is not configured.")
        if self._settings.tryon_budget_usd <= 0:
            return ProviderHealth(provider=self.name, available=False, detail="The try-on budget is zero.")
        return ProviderHealth(
            provider=self.name,
            available=True,
            detail="A paid call is allowed by configuration. Mannequin support is unverified.",
        )

    def _ensure_call_allowed(self, request: TryOnRequest, estimate: CostEstimate) -> None:
        if not request.garment or not request.mannequin:
            raise ProviderError("invalid_request", "The garment and mannequin images are required.", retryable=False)
        if not self._settings.allow_paid_inference:
            raise ProviderError("paid_inference_disabled", "Paid inference is disabled.", retryable=False)
        if _secret(self._settings) is None:
            raise ProviderError("missing_api_key", "The FASHN API key is not configured.", retryable=False)
        if estimate.usd > self._settings.tryon_budget_usd:
            raise ProviderError("budget_exceeded", "The estimate is above the configured budget.", retryable=False)

    def _ensure_identity(self, job: ProviderJob) -> None:
        if job.provider != self.name or not job.prediction_id:
            raise ProviderError("invalid_request", "The prediction does not belong to this provider.", retryable=False)
        if not self._settings.allow_paid_inference:
            raise ProviderError("paid_inference_disabled", "Paid inference is disabled.", retryable=False)

    def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        last_error: ProviderError | None = None
        for attempt in range(1, self._settings.fashn_max_retries + 1):
            try:
                with self._client() as client:
                    response = client.request(method, url, **kwargs)
            except httpx.TimeoutException as exc:
                last_error = ProviderError("timeout", "The provider timed out.", retryable=True)
                if attempt == self._settings.fashn_max_retries:
                    raise last_error from exc
                self._sleeper(self._backoff(attempt))
                continue
            if response.status_code == 429:
                last_error = ProviderError("rate_limited", "The provider rate limit was reached.", retryable=True)
                if attempt == self._settings.fashn_max_retries:
                    raise last_error
                self._sleeper(_retry_after(response, self._backoff(attempt)))
                continue
            if response.status_code in _RETRYABLE_STATUS:
                last_error = ProviderError("provider_unavailable", "The provider returned a server error.", retryable=True)
                if attempt == self._settings.fashn_max_retries:
                    raise last_error
                self._sleeper(self._backoff(attempt))
                continue
            if response.status_code in {401, 403}:
                raise ProviderError("authentication_failed", "The provider rejected the credentials.", retryable=False)
            if response.status_code >= 400:
                raise ProviderError("provider_rejected", _error_text(_safe_json(response)), retryable=False)
            return response
        raise last_error or ProviderError("provider_unavailable", "The provider request failed.", retryable=True)

    def _read_output(self, locator: str) -> bytes:
        if locator.startswith("data:"):
            try:
                header, encoded = locator.split(",", 1)
            except ValueError as exc:
                raise ProviderError("invalid_result", "The provider result was not a data URI.", retryable=False) from exc
            if "base64" not in header:
                raise ProviderError("invalid_result", "The provider result was not base64.", retryable=False)
            try:
                return base64.b64decode(encoded, validate=True)
            except ValueError as exc:
                raise ProviderError("invalid_result", "The provider result could not be decoded.", retryable=False) from exc
        if locator.startswith("https://"):
            return self._send("GET", locator).content
        raise ProviderError("invalid_result", "The provider result location is not supported.", retryable=False)

    def _client(self) -> httpx.Client:
        key = _secret(self._settings)
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        return httpx.Client(
            base_url="https://api.fashn.ai/v1",
            timeout=httpx.Timeout(self._settings.fashn_timeout_seconds),
            headers=headers,
            transport=self._transport,
        )

    def _record(
        self,
        timer: Stopwatch,
        estimated_usd: float,
        outcome: str,
        prediction_id: str | None,
        credits: int | None,
        error_code: str | None,
    ) -> None:
        if outcome not in {"submitted", "succeeded", "failed"}:
            return
        log_usage(
            self._settings.storage_dir / "usage.jsonl",
            UsageRecord(
                provider=self.name,
                prediction_id=prediction_id,
                outcome=outcome,  # type: ignore[arg-type]
                credits=credits,
                estimated_usd=estimated_usd,
                duration_seconds=round(timer.elapsed(), 6),
                error_code=error_code,
            ),
        )

    def _backoff(self, attempt: int) -> float:
        return float(attempt)


def _secret(settings: Settings) -> str | None:
    if settings.fashn_api_key is None:
        return None
    value = settings.fashn_api_key.get_secret_value().strip()
    return value or None


def _data_uri(content: bytes, media_type: str) -> str:
    encoded = base64.b64encode(content).decode("ascii")
    return f"data:{media_type};base64,{encoded}"


def _json_object(response: httpx.Response) -> dict[str, Any]:
    payload = _safe_json(response)
    if not isinstance(payload, dict):
        raise ProviderError("invalid_result", "The provider response was not a JSON object.", retryable=False)
    return payload


def _safe_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return {}


def _error_text(payload: dict[str, Any]) -> str:
    error = payload.get("error")
    if isinstance(error, dict):
        name = str(error.get("name") or "error")
        message = str(error.get("message") or "The provider rejected the request.")
        return f"{name}: {message}"[:300]
    if isinstance(error, str) and error:
        return error[:300]
    return "The provider rejected the request."


def _output_locator(payload: dict[str, Any]) -> str | None:
    output = payload.get("output")
    if isinstance(output, list) and output and isinstance(output[0], str):
        return output[0]
    return None


def _credits_header(response: httpx.Response) -> int | None:
    raw = response.headers.get("x-fashn-credits-used")
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _retry_after(response: httpx.Response, fallback: float) -> float:
    raw = response.headers.get("retry-after")
    if raw is None:
        return fallback
    try:
        return max(float(raw), 0.0)
    except ValueError:
        return fallback


def _image_size(content: bytes) -> tuple[int, int]:
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            return image.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ProviderError("invalid_result", "The provider result was not an image.", retryable=False) from exc
