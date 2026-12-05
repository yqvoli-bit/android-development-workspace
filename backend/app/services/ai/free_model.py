"""FreeModel gateway, using its Anthropic Messages-compatible API."""
from __future__ import annotations

from typing import Any

from backend.app.services.ai.base import AIProvider, ProviderError

FREEMODEL_BASE_URL = "https://freemodel.in"
FREEMODEL_MESSAGES_PATH = "/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class FreeModelProvider(AIProvider):
    id = "freemodel"
    display_name = "FreeModel"
    api_key_env = "FREEMODEL_API_KEY"

    def build_request(
        self,
        message: str,
        model: str,
        *,
        system_context: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        headers = {
            "x-api-key": self._require_api_key(),
            "anthropic-version": ANTHROPIC_VERSION,
        }
        messages: list[dict[str, str]] = []
        for turn in history or []:
            role = turn.get("role")
            content_text = (turn.get("content") or "").strip()
            if role not in ("user", "assistant") or not content_text:
                continue
            if not messages and role == "assistant":
                continue
            if messages and messages[-1]["role"] == role:
                messages[-1]["content"] += "\n\n" + content_text
            else:
                messages.append({"role": role, "content": content_text})
        if messages and messages[-1]["role"] == "user":
            messages[-1]["content"] += "\n\n" + message
        else:
            messages.append({"role": "user", "content": message})

        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": self.max_tokens,
            "messages": messages,
        }
        if system_context:
            payload["system"] = system_context
        return FREEMODEL_BASE_URL + FREEMODEL_MESSAGES_PATH, headers, payload

    def parse_response(self, body: Any) -> str:
        if not isinstance(body, dict):
            raise ProviderError("bad_response", self.id)
        blocks = body.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("bad_response", self.id)
        text = "".join(
            str(block.get("text", ""))
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()
        if not text:
            raise ProviderError("bad_response", self.id)
        return text
