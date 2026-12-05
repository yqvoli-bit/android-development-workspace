"""Common contract for AI providers.

Providers never expose their API key. Errors are reduced to a small set of
kinds with safe, fixed user-facing messages, so no upstream response body,
URL or header ever reaches the client or the logs.
"""
from __future__ import annotations

import json
import logging
import socket
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence
from backend.app.services.ai.response_validation import validate_response

log = logging.getLogger("lailu.ai")

MAX_RESPONSE_BYTES = 1_000_000

# Failures worth trying on another provider. Auth and invalid-request errors are
# not transient: retrying them elsewhere would hide a configuration or input bug.
TRANSIENT_KINDS = frozenset({"timeout", "network", "rate_limit", "server", "billing"})

USER_MESSAGES = {
    "not_configured": "This AI provider is not configured on the server.",
    "auth": "The AI provider rejected the server's credentials. Check the provider configuration.",
    "invalid_request": "The AI provider rejected the request.",
    "rate_limit": "The AI provider is rate limiting requests. Try again shortly.",
    "billing": "The AI provider has insufficient balance or requires billing.",
    "timeout": "The AI provider took too long to respond. Try again.",
    "network": "Could not reach the AI provider. Check the connection and try again.",
    "server": "The AI provider had an internal error. Try again shortly.",
    "bad_response": "The AI provider returned an unexpected response.",
}


class ProviderError(Exception):
    """A provider call failed. str(exc) is always a safe, user-facing message."""

    def __init__(self, kind: str, provider: str = "") -> None:
        self.kind = kind if kind in USER_MESSAGES else "server"
        self.provider = provider
        super().__init__(USER_MESSAGES[self.kind])

    @property
    def transient(self) -> bool:
        return self.kind in TRANSIENT_KINDS

    @property
    def user_message(self) -> str:
        return str(self)


@dataclass(frozen=True)
class ProviderReply:
    text: str
    provider: str
    model: str


# (url, headers, json_payload, timeout_seconds) -> parsed JSON body.
PostFn = Callable[[str, Mapping[str, str], Mapping[str, Any], float], Any]


def _kind_for_status(code: int) -> str:
    if code in (401, 403):
        return "auth"
    if code == 402:
        return "billing"
    if code == 429:
        return "rate_limit"
    if code >= 500:
        return "server"
    return "invalid_request"


def post_json(
    url: str,
    headers: Mapping[str, str],
    payload: Mapping[str, Any],
    timeout: float,
) -> Any:
    """POST a JSON payload with a hard timeout and return the parsed JSON body.

    Raises ProviderError for every failure. The response body of an HTTP error
    is deliberately not read or surfaced.
    """
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ProviderError(_kind_for_status(exc.code)) from None
    except (TimeoutError, socket.timeout):
        raise ProviderError("timeout") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise ProviderError("timeout") from None
        raise ProviderError("network") from None
    except OSError:
        raise ProviderError("network") from None

    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("bad_response")
    try:
        return json.loads(raw)
    except ValueError:
        raise ProviderError("bad_response") from None


class AIProvider(ABC):
    """Base class for every chat provider.

    Subclasses set `id`, `display_name` and `api_key_env`, then implement
    `build_request` and `parse_response`. The base class handles configuration
    checks, model validation, transport and the common error mapping.
    """

    id: str = ""
    display_name: str = ""
    api_key_env: str = ""

    def __init__(
        self,
        *,
        api_key: str | None,
        models: Sequence[str],
        timeout: float,
        max_tokens: int,
        post: PostFn | None = None,
    ) -> None:
        cleaned = (api_key or "").strip()
        self._api_key: str | None = cleaned or None
        seen: list[str] = []
        for model in models:
            if model and model not in seen:
                seen.append(model)
        self._models: tuple[str, ...] = tuple(seen)
        self.timeout = timeout
        self.max_tokens = max_tokens
        self._post: PostFn = post or post_json

    @property
    def configured(self) -> bool:
        return self._api_key is not None

    @property
    def models(self) -> tuple[str, ...]:
        """Models configured for this provider, whether or not it is usable."""
        return self._models

    @property
    def available_models(self) -> tuple[str, ...]:
        """Models that can actually be used right now."""
        return self._models if self.configured else ()

    def supports_model(self, model: str) -> bool:
        return model in self.available_models

    def status(self) -> dict[str, Any]:
        """Public, secret-free description used by the frontend."""
        if not self.configured:
            reason: str | None = f"Set {self.api_key_env} on the server to enable this provider."
        elif not self._models:
            reason = "No models are configured for this provider."
        else:
            reason = None
        return {
            "id": self.id,
            "name": self.display_name,
            "configured": self.configured,
            "available": bool(self.available_models),
            "models": list(self.available_models),
            "reason": reason,
        }

    def generate(
        self,
        message: str,
        model: str,
        *,
        system_context: str | None = None,
        history: Sequence[Mapping[str, str]] | None = None,
    ) -> ProviderReply:
        if not self.configured:
            raise ProviderError("not_configured", self.id)
        if not self.supports_model(model):
            raise ProviderError("invalid_request", self.id)
        req_kwargs: dict[str, Any] = {}
        if system_context:
            req_kwargs["system_context"] = system_context
        if history:
            req_kwargs["history"] = history
        url, headers, payload = self.build_request(message, model, **req_kwargs)
        try:
            body = self._post(url, headers, payload, self.timeout)
        except ProviderError as exc:
            exc.provider = self.id
            log.warning("provider=%s model=%s failed kind=%s", self.id, model, exc.kind)
            raise
        try:
            parsed_text = self.parse_response(body)
            text = validate_response(parsed_text)
            if text is None:
                raise ProviderError("bad_response", self.id)
        except ProviderError as exc:
            exc.provider = self.id
            log.warning("provider=%s model=%s failed kind=%s", self.id, model, exc.kind)
            raise
        return ProviderReply(text=text, provider=self.id, model=model)

    @abstractmethod
    def build_request(self, message: str, model: str, *, system_context: str | None = None) -> tuple[str, dict[str, str], dict[str, Any]]:
        """Return (url, headers, payload). Only this method touches the API key."""

    @abstractmethod
    def parse_response(self, body: Any) -> str:
        """Return the reply text, or raise ProviderError("bad_response")."""

    def _require_api_key(self) -> str:
        if self._api_key is None:
            raise ProviderError("not_configured", self.id)
        return self._api_key
