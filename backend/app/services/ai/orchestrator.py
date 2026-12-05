"""Task-aware AI model selection with safe transient-error fallback."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from functools import lru_cache

import backend.app.core.config  # noqa: F401

from backend.app.services.ai.base import ProviderError
from backend.app.services.ai.capabilities import (
    get_capability_score,
    load_capability_profiles,
)
from backend.app.services.ai.registry import ProviderRegistry, build_registry
from backend.app.services.ai.task_detector import detect_task
from backend.app.services.ai.reasoning import build_system_context

log = logging.getLogger("lailu.ai")
MODES = ("auto", "manual")
DEFAULT_RATE_LIMIT_COOLDOWN = 60.0
DEFAULT_CIRCUIT_BREAKER_THRESHOLD = 3


class SelectionError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class NoProviderAvailable(Exception):
    """No configured provider has a usable model."""


class AllProvidersFailed(Exception):
    def __init__(self, attempted: list[str]) -> None:
        self.attempted = attempted
        super().__init__("All configured AI providers are temporarily unavailable.")


@dataclass(frozen=True)
class ChatOutcome:
    reply: str
    provider: str
    model: str
    mode: str
    task_category: str = "general"
    task_confidence: float = 0.0
    selection_reason: str = ""
    capability_score: float | None = None
    is_fallback: bool = False


class Orchestrator:
    def __init__(
        self,
        registry: ProviderRegistry,
        capability_profiles=None,
        cooldown_seconds: float = DEFAULT_RATE_LIMIT_COOLDOWN,
        clock=None,
        circuit_breaker_threshold: int = DEFAULT_CIRCUIT_BREAKER_THRESHOLD,
    ) -> None:
        self.registry = registry
        self.capability_profiles = capability_profiles or {}
        self.cooldown_seconds = max(0.0, cooldown_seconds)
        self.circuit_breaker_threshold = max(1, circuit_breaker_threshold)
        self._clock = clock or time.monotonic
        self._cooldowns: dict[str, float] = {}
        self._failure_counts: dict[str, int] = {}

    def chat(
        self,
        message: str,
        *,
        mode: str,
        provider_id: str | None = None,
        model: str | None = None,
        system_context: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> ChatOutcome:
        if mode == "manual":
            return self._manual(message, provider_id, model, system_context, history)
        if mode == "auto":
            return self._auto(message, system_context, history)
        raise SelectionError(400, "Unknown mode. Use 'auto' or 'manual'.")

    def _manual(
        self,
        message: str,
        provider_id: str | None,
        model: str | None,
        system_context: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> ChatOutcome:
        if not provider_id or not model:
            raise SelectionError(
                400, "Manual mode needs both a provider and a model."
            )

        provider = self.registry.get(provider_id)
        if provider is None:
            raise SelectionError(400, "Unknown provider.")
        if not provider.configured:
            raise SelectionError(
                503, f"{provider.display_name} is not configured on the server."
            )
        if not provider.supports_model(model):
            raise SelectionError(
                400, "That model is not available for this provider."
            )

        task = detect_task(message)
        combined_context = build_system_context(task.category, system_context)
        gen_kwargs = {"system_context": combined_context}
        if history:
            gen_kwargs["history"] = history
        reply = provider.generate(message, model, **gen_kwargs)

        score = get_capability_score(
            self.capability_profiles, provider.id, model, task.category
        )

        return ChatOutcome(
            reply.text,
            reply.provider,
            reply.model,
            "manual",
            task.category,
            task.confidence,
            "Model selected manually by the user.",
            score,
        )

    def _auto(
        self,
        message: str,
        system_context: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> ChatOutcome:
        task = detect_task(message)
        combined_context = build_system_context(task.category, system_context)

        providers = [
            provider
            for provider in self.registry.ordered()
            if provider.available_models
        ]
        if not providers:
            raise NoProviderAvailable()

        provider_order = {
            provider.id: index for index, provider in enumerate(providers)
        }

        candidates = []
        for provider in providers:
            for model_index, model_id in enumerate(provider.available_models):
                score = get_capability_score(
                    self.capability_profiles,
                    provider.id,
                    model_id,
                    task.category,
                )
                candidates.append(
                    {
                        "provider": provider,
                        "model": model_id,
                        "score": score,
                        "provider_order": provider_order[provider.id],
                        "model_order": model_index,
                    }
                )

        # Explicit scores always rank above unknown capabilities.
        # Sorting is stable and preserves provider/model order for ties.
        has_scores = any(item["score"] is not None for item in candidates)

        candidates.sort(
            key=lambda item: (
                0 if item["score"] is not None else 1,
                -(item["score"] or 0.0),
                item["provider_order"],
                item["model_order"],
            )
        )

        attempted: list[str] = []
        now = self._clock()
        self._cooldowns = {
            provider_id: expiry
            for provider_id, expiry in self._cooldowns.items()
            if expiry > now
        }

        for item in candidates:
            provider = item["provider"]
            if provider.id in self._cooldowns:
                if provider.id not in attempted:
                    attempted.append(provider.id)
                continue
            provider = item["provider"]
            model_id = item["model"]
            score = item["score"]

            try:
                gen_kwargs = {"system_context": combined_context}
                if history:
                    gen_kwargs["history"] = history
                reply = provider.generate(message, model_id, **gen_kwargs)
            except ProviderError as exc:
                if not exc.transient:
                    raise

                log.warning(
                    "auto mode: transient failure from %s/%s (%s)",
                    provider.id,
                    model_id,
                    exc.kind,
                )
                if provider.id not in attempted:
                    attempted.append(provider.id)
                if exc.kind in ("rate_limit", "billing") and self.cooldown_seconds > 0:
                    self._cooldowns[provider.id] = (
                        self._clock() + self.cooldown_seconds
                    )
                    self._failure_counts.pop(provider.id, None)
                else:
                    failures = self._failure_counts.get(provider.id, 0) + 1
                    if failures >= self.circuit_breaker_threshold and self.cooldown_seconds > 0:
                        self._cooldowns[provider.id] = (
                            self._clock() + self.cooldown_seconds
                        )
                        self._failure_counts.pop(provider.id, None)
                        log.warning(
                            "auto mode: circuit breaker opened for %s after %d failures",
                            provider.id,
                            failures,
                        )
                    else:
                        self._failure_counts[provider.id] = failures
                continue

            if score is not None:
                reason = (
                    f"Highest configured capability score for "
                    f"{task.category}: {score:.2f}."
                )
            elif has_scores:
                reason = (
                    "Fallback model: no capability score is configured "
                    f"for {task.category}."
                )
            else:
                reason = (
                    "Provider priority and configured model order; "
                    f"no capability scores are configured for {task.category}."
                )

            self._failure_counts.pop(provider.id, None)
            used_fallback = bool(attempted)
            if used_fallback:
                reason = f"Fallback after {', '.join(attempted)} failed. {reason}"

            return ChatOutcome(
                reply.text,
                reply.provider,
                reply.model,
                "auto",
                task.category,
                task.confidence,
                reason,
                score,
                used_fallback,
            )

        raise AllProvidersFailed(attempted)


@lru_cache(maxsize=1)
def get_orchestrator() -> Orchestrator:
    """Build the process-wide orchestrator from the current environment."""
    return Orchestrator(
        build_registry(os.environ),
        load_capability_profiles(os.environ),
    )
