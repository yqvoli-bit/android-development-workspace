"""Reusable OpenAI-compatible Chat Completions adapter for Lailu.

Unlocks Groq, local llama.cpp (llama-server), and other OpenAI-compatible
endpoints with zero external dependencies.
"""
from __future__ import annotations

from typing import Any

from backend.app.services.ai.base import AIProvider, ProviderError


class OpenAICompatibleProvider(AIProvider):
    """Base adapter for any provider exposing POST /chat/completions."""

    base_url: str = ""
    chat_path: str = "/chat/completions"
    extra_headers: dict[str, str] = {}
    require_auth_header: bool = True

    def _endpoint_url(self) -> str:
        return self.base_url.rstrip("/") + self.chat_path

    def _auth_headers(self) -> dict[str, str]:
        headers = dict(self.extra_headers)
        if self.require_auth_header:
            headers["Authorization"] = f"Bearer {self._require_api_key()}"
        return headers

    def build_request(
        self,
        message: str,
        model: str,
        *,
        system_context: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        messages: list[dict[str, str]] = []
        if system_context:
            messages.append({"role": "system", "content": system_context})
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
        return self._endpoint_url(), self._auth_headers(), payload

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


class GroqProvider(OpenAICompatibleProvider):
    """Groq Cloud free-tier and fast LPU inference."""

    id = "groq"
    display_name = "Groq"
    api_key_env = "GROQ_API_KEY"
    base_url = "https://api.groq.com/openai/v1"


class LocalLLMProvider(OpenAICompatibleProvider):
    """Local llama.cpp (llama-server) running on-device in Termux.

    Uses LAILU_LOCAL_LLM_URL (for example http://127.0.0.1:8080/v1) in place
    of an API key so it stays disabled unless explicitly configured.
    """

    id = "local_llm"
    display_name = "Local LLM (llama.cpp)"
    api_key_env = "LAILU_LOCAL_LLM_URL"
    require_auth_header = False

    def _endpoint_url(self) -> str:
        base = self._require_api_key().rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return base + self.chat_path
