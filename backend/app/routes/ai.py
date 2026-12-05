"""Read-only AI provider, model, and usage discovery. Never returns API keys."""
from typing import Any

from fastapi import APIRouter

from backend.app.schemas import ModelInfo, ModelsResponse, ProviderStatus, ProvidersResponse
from backend.app.services.ai.orchestrator import get_orchestrator
from backend.app.services.ai.telemetry import check_budget_guard, get_usage_summary

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/providers", response_model=ProvidersResponse)
def providers() -> ProvidersResponse:
    registry = get_orchestrator().registry
    return ProvidersResponse(
        providers=[ProviderStatus(**p.status()) for p in registry.ordered()],
        priority=[p.id for p in registry.ordered()],
    )


@router.get("/models", response_model=ModelsResponse)
def models() -> ModelsResponse:
    registry = get_orchestrator().registry
    return ModelsResponse(
        models=[
            ModelInfo(provider=p.id, model=m)
            for p in registry.ordered()
            for m in p.available_models
        ]
    )


@router.get("/usage")
def usage() -> dict[str, Any]:
    summary = get_usage_summary()
    allowed, reason = check_budget_guard()
    summary["budget_allowed"] = allowed
    summary["budget_message"] = reason
    return summary
