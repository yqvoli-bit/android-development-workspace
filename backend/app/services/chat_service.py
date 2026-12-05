import os
"""Cloud AI routing with a limited local offline fallback."""
from backend.app.schemas import ChatResponse
from backend.app.services.ai.base import ProviderError
from backend.app.services.ai.orchestrator import (
    AllProvidersFailed,
    NoProviderAvailable,
    Orchestrator,
    SelectionError,
    get_orchestrator,
)
import os
import time
from backend.app.services.ai.collaboration import run_collaboration
from backend.app.services.ai.telemetry import (
    check_budget_guard,
    estimate_tokens,
    record_usage,
)
from backend.app.services.offline.assistant import generate_offline_reply


class DemoProvider:
    name = "demo"
    model = "demo"

    def generate_reply(self, message: str, mode: str) -> ChatResponse:
        return ChatResponse(
            reply=(
                "This is a temporary demo response from the Lailu backend. "
                "No AI model is connected yet. You said: "
                f"“{message[:200]}”"
            ),
            provider=self.name,
            model=self.model,
            is_demo=True,
            mode=mode,
        )


class ChatServiceError(Exception):
    """Carries an HTTP status and a safe message to the route layer."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def _safe_check_budget() -> tuple[bool, str | None]:
    try:
        return check_budget_guard()
    except Exception:
        return True, None


def _safe_record_usage(**kwargs) -> None:
    try:
        record_usage(**kwargs)
    except Exception:
        pass


def _offline_response(message: str, *, reason: str | None = None) -> ChatResponse:
    return ChatResponse(
        reply=generate_offline_reply(message),
        provider="local",
        model="offline-v1",
        is_demo=False,
        is_offline=True,
        mode="auto",
        selection_reason=reason or "Local offline assistant; no cloud model was used.",
    )


def get_reply(
    message: str,
    *,
    mode: str = "auto",
    provider: str | None = None,
    model: str | None = None,
    orchestrator: Orchestrator | None = None,
    system_context: str | None = None,
    images: list[dict[str, str]] | None = None,
    history: list[dict[str, str]] | None = None,
    collab_mode: str = "normal",
) -> ChatResponse:
    engine = orchestrator or get_orchestrator()
    started_at = time.monotonic()
    input_est = estimate_tokens(message) + estimate_tokens(system_context)

    allowed, budget_reason = _safe_check_budget()
    if not allowed:
        if mode == "auto":
            return _offline_response(
                message,
                reason=f"{budget_reason} Switched to local offline assistant.",
            )
        raise ChatServiceError(429, budget_reason or "Budget limit reached.")

    if images:
        gemini = None
        if hasattr(engine.registry, "get"):
            gemini = engine.registry.get("gemini")
        elif hasattr(engine.registry, "providers") and isinstance(engine.registry.providers, dict):
            gemini = engine.registry.providers.get("gemini")

        if gemini is None:
            api_key = os.getenv("GEMINI_API_KEY", "").strip()
            if api_key:
                from backend.app.services.ai.gemini import GeminiProvider
                gemini = GeminiProvider(
                    api_key=api_key,
                    models=("gemini-3.5-flash-lite",),
                    timeout=45.0,
                    max_tokens=1024,
                )

        if gemini is not None:
            models = getattr(gemini, "models", ()) or ()
            vision_model = (
                model
                if (provider == "gemini" and model)
                else (models[0] if models else "gemini-3.5-flash-lite")
            )
            try:
                vis_kwargs = {
                    "system_context": system_context,
                    "images": images,
                }
                if history:
                    vis_kwargs["history"] = history
                reply_text = gemini.complete_with_images(
                    message,
                    vision_model,
                    **vis_kwargs,
                )
                return ChatResponse(
                    reply=reply_text,
                    provider="gemini",
                    model=vision_model,
                    is_demo=False,
                    is_offline=False,
                    mode=mode,
                    selection_reason="Gemini Vision analyzed your attached image(s).",
                )
            except ProviderError as exc:
                raise ChatServiceError(502, exc.user_message) from None


    if mode == "auto" and not engine.registry.any_available():
        return _offline_response(message)

    try:
        chat_kwargs = {
            "mode": mode,
            "provider_id": provider,
            "model": model,
            "system_context": system_context,
        }
        if history:
            chat_kwargs["history"] = history
        collab_notes = ""
        if (collab_mode or "normal").strip().lower() != "normal":
            collab_res = run_collaboration(
                engine,
                message,
                collab_mode=collab_mode,
                routing_mode=mode,
                provider_id=provider,
                model=model,
                system_context=system_context,
                history=history,
            )
            outcome = collab_res.outcome
            collab_notes = collab_res.review_notes
        else:
            outcome = engine.chat(message, **chat_kwargs)

    except SelectionError as exc:
        raise ChatServiceError(exc.status_code, exc.message) from None

    except (NoProviderAvailable, AllProvidersFailed):
        if mode == "auto":
            return _offline_response(message)
        raise ChatServiceError(
            503, "The selected AI provider is unavailable."
        ) from None

    except ProviderError as exc:
        if mode == "auto" and exc.kind in (
            "not_configured", "timeout", "network", "rate_limit", "server", "billing"
        ):
            return _offline_response(message)

        status = (
            503 if exc.kind in (
                "not_configured", "timeout", "network", "rate_limit", "server", "billing"
            ) else 502
        )
        raise ChatServiceError(status, exc.user_message) from None

    _safe_record_usage(
        provider=outcome.provider,
        model=outcome.model,
        task_category=outcome.task_category or "general",
        input_tokens=input_est,
        output_tokens=estimate_tokens(outcome.reply),
        latency_ms=int((time.monotonic() - started_at) * 1000),
        status="ok",
        is_fallback=outcome.is_fallback,
    )
    return ChatResponse(
        reply=outcome.reply,
        provider=outcome.provider,
        model=outcome.model,
        is_demo=False,
        is_offline=False,
        mode=outcome.mode,
        task_category=outcome.task_category,
        task_confidence=outcome.task_confidence,
        selection_reason=(
            f"{outcome.selection_reason} ({collab_notes})".strip()
            if collab_notes
            else outcome.selection_reason
        ),
        capability_score=outcome.capability_score,
    )
