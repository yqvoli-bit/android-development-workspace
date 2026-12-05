"""OpenRouter, using its OpenAI-compatible chat completions API."""
from __future__ import annotations

from typing import Any

from backend.app.services.ai.base import AIProvider, ProviderError

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_CHAT_PATH = "/chat/completions"


class OpenRouterProvider(AIProvider):
    id = "openrouter"
    display_name = "OpenRouter"
    api_key_env = "OPENROUTER_API_KEY"

    def build_request(
        self,
        message: str,
        model: str,
        *,
        system_context: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        headers = {
            "Authorization": f"Bearer {self._require_api_key()}",
            "X-Title": "Lailu",
        }
        messages: list[dict[str, str]] = []
        for turn in history or []:
            role = turn.get("role")
            content_text = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content_text:
                messages.append({"role": role, "content": content_text})
        messages.append({"role": "user", "content": message})

        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": self.max_tokens,
            "messages": messages,
        }
        if system_context:
            payload["messages"].insert(0, {"role": "system", "content": system_context})
        return OPENROUTER_BASE_URL + OPENROUTER_CHAT_PATH, headers, payload

    def parse_response(self, body: Any) -> str:
        if not isinstance(body, dict):
            raise ProviderError("bad_response", self.id)
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("bad_response", self.id) from None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("bad_response", self.id)
        return content.strip()
