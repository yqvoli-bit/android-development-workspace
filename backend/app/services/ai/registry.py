"""Builds the provider registry from configuration.

Configuration is read from environment variables only:
  LAILU_PROVIDER_PRIORITY   comma-separated provider ids, highest priority first
  LAILU_FREEMODEL_MODELS    comma-separated model ids for FreeModel
  LAILU_GEMINI_MODELS       comma-separated model ids for Google Gemini (no default)
  LAILU_OPENROUTER_MODELS   comma-separated model ids for OpenRouter (no default)
  LAILU_GROQ_MODELS         comma-separated model ids for Groq (optional)
  LAILU_LOCAL_LLM_MODELS    comma-separated model ids for local llama.cpp (optional)
  LAILU_AI_TIMEOUT_SECONDS  per-request timeout (default 30)
  LAILU_AI_MAX_TOKENS       max tokens per reply (default 1024)
"""
from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence

from backend.app.services.ai.base import AIProvider, PostFn
from backend.app.services.ai.free_model import FreeModelProvider
from backend.app.services.ai.gemini import GeminiProvider
from backend.app.services.ai.openai_compatible import GroqProvider, LocalLLMProvider
from backend.app.services.ai.openrouter import OpenRouterProvider

log = logging.getLogger("lailu.ai")

PROVIDER_CLASSES: dict[str, type[AIProvider]] = {
    FreeModelProvider.id: FreeModelProvider,
    GeminiProvider.id: GeminiProvider,
    OpenRouterProvider.id: OpenRouterProvider,
    GroqProvider.id: GroqProvider,
    LocalLLMProvider.id: LocalLLMProvider,
}

DEFAULT_PRIORITY: tuple[str, ...] = ("freemodel", "gemini", "openrouter")
OPTIONAL_PROVIDERS: frozenset[str] = frozenset({"groq", "local_llm"})

# Only models we have actually verified get a default. Everything else is
# opt-in through configuration, so no model availability is invented.
DEFAULT_MODELS: dict[str, tuple[str, ...]] = {
    "freemodel": ("claude-haiku-5.5",),
    "gemini": (),
    "openrouter": (),
    "groq": ("llama-3.3-70b-versatile",),
    "local_llm": (),
}


class ProviderRegistry:
    def __init__(self, providers: Iterable[AIProvider]) -> None:
        self._providers: dict[str, AIProvider] = {p.id: p for p in providers}

    def get(self, provider_id: str) -> AIProvider | None:
        return self._providers.get(provider_id)

    def ordered(self) -> list[AIProvider]:
        """Providers in priority order."""
        return list(self._providers.values())

    def any_available(self) -> bool:
        return any(p.available_models for p in self._providers.values())

    def __len__(self) -> int:
        return len(self._providers)


def _csv(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _number(value: str | None, default: float, *, minimum: float) -> float:
    try:
        parsed = float(value) if value else default
    except ValueError:
        return default
    return parsed if parsed >= minimum else default


def _optional_provider_enabled(provider_id: str, env: Mapping[str, str]) -> bool:
    cls = PROVIDER_CLASSES[provider_id]
    models_var = f"LAILU_{provider_id.upper()}_MODELS"
    return bool((env.get(cls.api_key_env) or "").strip() or (env.get(models_var) or "").strip())


def build_registry(env: Mapping[str, str], post: PostFn | None = None) -> ProviderRegistry:
    """Create providers from an environment mapping. `post` is for tests only."""
    timeout = _number(env.get("LAILU_AI_TIMEOUT_SECONDS"), 30.0, minimum=1.0)
    max_tokens = int(_number(env.get("LAILU_AI_MAX_TOKENS"), 1024.0, minimum=1.0))

    requested = _csv(env.get("LAILU_PROVIDER_PRIORITY")) or DEFAULT_PRIORITY
    order: list[str] = []
    for provider_id in requested:
        if provider_id not in PROVIDER_CLASSES:
            log.warning("ignoring unknown provider in LAILU_PROVIDER_PRIORITY: %s", provider_id)
        elif provider_id not in order:
            order.append(provider_id)

    for provider_id in PROVIDER_CLASSES:
        if provider_id in order:
            continue
        if provider_id in OPTIONAL_PROVIDERS and not _optional_provider_enabled(provider_id, env):
            continue
        order.append(provider_id)

    providers: list[AIProvider] = []
    for provider_id in order:
        cls = PROVIDER_CLASSES[provider_id]
        models_var = f"LAILU_{provider_id.upper()}_MODELS"
        models: Sequence[str] = (
            _csv(env[models_var]) if models_var in env else DEFAULT_MODELS[provider_id]
        )
        providers.append(
            cls(
                api_key=env.get(cls.api_key_env),
                models=models,
                timeout=timeout,
                max_tokens=max_tokens,
                post=post,
            )
        )
    return ProviderRegistry(providers)
