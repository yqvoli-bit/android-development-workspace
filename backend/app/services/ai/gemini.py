"""Google Gemini provider using the official Generative Language REST API (text + vision)."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from backend.app.services.ai.base import AIProvider, ProviderError

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_SAFE_MODEL_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class GeminiProvider(AIProvider):
    id = "gemini"
    display_name = "Google Gemini"
    api_key_env = "GEMINI_API_KEY"

    def build_request(
        self,
        message: str,
        model: str,
        *,
        system_context: str | None = None,
        images: list[dict[str, str]] | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        if not _SAFE_MODEL_RE.match(model):
            raise ProviderError("invalid_request", self.id)

        headers = {
            "x-goog-api-key": self._require_api_key(),
        }
        contents: list[dict[str, Any]] = []
        for turn in history or []:
            role = turn.get("role")
            content_text = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content_text:
                contents.append({
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": content_text}],
                })

        parts: list[dict[str, Any]] = [{"text": message}]
        for img in images or []:
            mime = img.get("mime_type")
            b64 = img.get("data")
            if mime and b64:
                parts.append({"inlineData": {"mimeType": mime, "data": b64}})

        contents.append({"role": "user", "parts": parts})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": self.max_tokens,
            },
        }
        if system_context:
            payload["systemInstruction"] = {
                "parts": [{"text": system_context}],
            }

        url = f"{GEMINI_BASE_URL}/models/{model}:generateContent"
        return url, headers, payload

    def complete_with_images(
        self,
        message: str,
        model: str,
        *,
        system_context: str | None = None,
        images: list[dict[str, str]] | None = None,
        history: list[dict[str, str]] | None = None,
        timeout: float = 45.0,
    ) -> str:
        """Send a multimodal (text + inline image) request directly to Gemini."""
        url, headers, payload = self.build_request(
            message,
            model,
            system_context=system_context,
            images=images,
            history=history,
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            kind = "auth" if exc.code in (401, 403) else ("rate_limit" if exc.code == 429 else "server")
            raise ProviderError(kind, self.id) from None
        except TimeoutError:
            raise ProviderError("timeout", self.id) from None
        except Exception:
            raise ProviderError("network", self.id) from None

        return self.parse_response(body)

    def parse_response(self, body: Any) -> str:
        if not isinstance(body, dict):
            raise ProviderError("bad_response", self.id)

        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ProviderError("bad_response", self.id)

        first = candidates[0]
        if not isinstance(first, dict):
            raise ProviderError("bad_response", self.id)

        content = first.get("content")
        if not isinstance(content, dict):
            raise ProviderError("bad_response", self.id)

        parts = content.get("parts")
        if not isinstance(parts, list):
            raise ProviderError("bad_response", self.id)

        text = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()

        if not text:
            raise ProviderError("bad_response", self.id)

        return text
