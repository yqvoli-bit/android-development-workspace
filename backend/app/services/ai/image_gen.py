"""$0-cost image generation service via Cloudflare Workers AI (FLUX.1-schnell)."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from backend.app.services.ai.telemetry import check_budget_guard, record_usage

DEFAULT_CF_IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
MAX_PROMPT_LENGTH = 2048
MAX_STEPS = 8
DEFAULT_STEPS = 4

PostFn = Callable[[str, dict[str, str], dict[str, Any], float], Any]


class ImageGenError(Exception):
    """Safe, user-facing image generation error."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class GeneratedImage:
    provider: str
    model: str
    prompt: str
    image_base64: str
    data_uri: str
    steps: int


def _default_post(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float) -> Any:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise ImageGenError(502, "Cloudflare image generation authentication failed.") from None
        if exc.code == 429:
            raise ImageGenError(429, "Cloudflare daily free image quota or rate limit reached.") from None
        raise ImageGenError(502, f"Image generation provider returned HTTP {exc.code}.") from None
    except urllib.error.URLError:
        raise ImageGenError(503, "Could not reach Cloudflare image generation service.") from None
    except TimeoutError:
        raise ImageGenError(504, "Image generation timed out.") from None
    except json.JSONDecodeError:
        raise ImageGenError(502, "Received an invalid response from the image provider.") from None


class CloudflareImageGenerator:
    """Generates images via Cloudflare Workers AI REST API."""

    provider_id = "cloudflare"

    def __init__(
        self,
        *,
        account_id: str | None = None,
        api_token: str | None = None,
        model: str = DEFAULT_CF_IMAGE_MODEL,
        timeout: float = 60.0,
        post: PostFn | None = None,
    ) -> None:
        self.account_id = (account_id if account_id is not None else os.getenv("CLOUDFLARE_ACCOUNT_ID", "")).strip()
        self.api_token = (api_token if api_token is not None else os.getenv("CLOUDFLARE_API_TOKEN", "")).strip()
        self.model = model.strip() or DEFAULT_CF_IMAGE_MODEL
        self.timeout = max(5.0, float(timeout))
        self._post = post or _default_post

    @property
    def configured(self) -> bool:
        return bool(self.account_id and self.api_token)

    def generate(self, prompt: str, *, steps: int = DEFAULT_STEPS) -> GeneratedImage:
        if not self.configured:
            raise ImageGenError(
                503,
                "Cloudflare image generation is not configured. Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.",
            )

        cleaned_prompt = (prompt or "").strip()
        if not cleaned_prompt:
            raise ImageGenError(400, "Please provide an image prompt.")
        if len(cleaned_prompt) > MAX_PROMPT_LENGTH:
            cleaned_prompt = cleaned_prompt[:MAX_PROMPT_LENGTH]

        clamped_steps = max(1, min(MAX_STEPS, int(steps)))

        try:
            allowed, reason = check_budget_guard()
        except Exception:
            allowed, reason = True, None
        if not allowed:
            raise ImageGenError(429, reason or "Budget limit reached.")

        url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run/{self.model}"
        headers = {"Authorization": f"Bearer {self.api_token}"}
        payload = {"prompt": cleaned_prompt, "steps": clamped_steps}

        started = time.monotonic()
        body = self._post(url, headers, payload, self.timeout)

        image_b64 = ""
        if isinstance(body, dict):
            if isinstance(body.get("result"), dict):
                image_b64 = str(body["result"].get("image") or "").strip()
            elif isinstance(body.get("image"), str):
                image_b64 = body["image"].strip()

        if not image_b64:
            raise ImageGenError(502, "Image provider did not return an image.")

        try:
            record_usage(
                provider=self.provider_id,
                model=self.model,
                task_category="image_generation",
                input_tokens=0,
                output_tokens=0,
                latency_ms=int((time.monotonic() - started) * 1000),
                status="ok",
                estimated_cost_usd=0.0,
            )
        except Exception:
            pass

        return GeneratedImage(
            provider=self.provider_id,
            model=self.model,
            prompt=cleaned_prompt,
            image_base64=image_b64,
            data_uri=f"data:image/jpeg;base64,{image_b64}",
            steps=clamped_steps,
        )
