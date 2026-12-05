"""Selective multi-model collaboration modes with hard step and budget caps."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.app.services.ai.orchestrator import ChatOutcome, Orchestrator
from backend.app.services.ai.telemetry import check_budget_guard

COLLABORATION_MODES = ("normal", "enhanced", "deep_research", "coding_review")


@dataclass(frozen=True)
class CollaborationResult:
    outcome: ChatOutcome
    collab_mode: str
    steps_executed: int = 1
    models_used: list[str] = field(default_factory=list)
    review_notes: str = ""


def _safe_budget_ok() -> bool:
    try:
        allowed, _ = check_budget_guard()
        return allowed
    except Exception:
        return True


def _run_step(
    orchestrator: Orchestrator,
    prompt: str,
    *,
    routing_mode: str,
    provider_id: str | None,
    model: str | None,
    system_context: str | None,
    history: list[dict[str, str]] | None = None,
) -> ChatOutcome:
    return orchestrator.chat(
        prompt,
        mode=routing_mode,
        provider_id=provider_id,
        model=model,
        system_context=system_context,
        history=history,
    )


def run_collaboration(
    orchestrator: Orchestrator,
    message: str,
    *,
    collab_mode: str = "normal",
    routing_mode: str = "auto",
    provider_id: str | None = None,
    model: str | None = None,
    system_context: str | None = None,
    history: list[dict[str, str]] | None = None,
) -> CollaborationResult:
    """Execute a request using the selected collaboration workflow."""
    mode = (collab_mode or "normal").strip().lower()
    if mode not in COLLABORATION_MODES:
        mode = "normal"

    # Step 1: Primary response (always runs).
    primary = _run_step(
        orchestrator,
        message,
        routing_mode=routing_mode,
        provider_id=provider_id,
        model=model,
        system_context=system_context,
        history=history,
    )
    models_used = [f"{primary.provider}/{primary.model}"]

    if mode == "normal":
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=1,
            models_used=models_used,
        )

    if not _safe_budget_ok():
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=1,
            models_used=models_used,
            review_notes="Skipped extra review pass because a budget limit was reached.",
        )

    if mode == "enhanced":
        review_prompt = (
            "Review and improve the draft answer below for accuracy, clarity, and completeness. "
            "Keep the final answer direct and well-structured.\n\n"
            f"Original question:\n{message}\n\n"
            f"Draft answer:\n{primary.reply}"
        )
        try:
            reviewed = _run_step(
                orchestrator,
                review_prompt,
                routing_mode="auto",
                provider_id=None,
                model=None,
                system_context=system_context,
            )
            models_used.append(f"{reviewed.provider}/{reviewed.model}")
            return CollaborationResult(
                outcome=reviewed,
                collab_mode=mode,
                steps_executed=2,
                models_used=models_used,
                review_notes="Draft reviewed and refined in enhanced mode.",
            )
        except Exception:
            return CollaborationResult(
                outcome=primary,
                collab_mode=mode,
                steps_executed=1,
                models_used=models_used,
                review_notes="Review pass unavailable; returned primary draft.",
            )

    if mode == "coding_review":
        review_prompt = (
            "Act as a senior software reviewer. Inspect the proposed solution below for bugs, "
            "edge cases, security issues, and maintainability. Return the corrected final solution "
            "and briefly note any fixes made.\n\n"
            f"Task:\n{message}\n\n"
            f"Proposed solution:\n{primary.reply}"
        )
        try:
            reviewed = _run_step(
                orchestrator,
                review_prompt,
                routing_mode="auto",
                provider_id=None,
                model=None,
                system_context=system_context,
            )
            models_used.append(f"{reviewed.provider}/{reviewed.model}")
            return CollaborationResult(
                outcome=reviewed,
                collab_mode=mode,
                steps_executed=2,
                models_used=models_used,
                review_notes="Code reviewed for bugs, edge cases, and security.",
            )
        except Exception:
            return CollaborationResult(
                outcome=primary,
                collab_mode=mode,
                steps_executed=1,
                models_used=models_used,
                review_notes="Code review pass unavailable; returned primary solution.",
            )

    # deep_research: Step 2 (critique & evidence gaps) + Step 3 (final synthesis)
    critique_prompt = (
        "Identify any missing angles, weak assumptions, or counterarguments in the research draft below. "
        "List concise bullet points only.\n\n"
        f"Research question:\n{message}\n\n"
        f"Initial draft:\n{primary.reply}"
    )
    try:
        critique = _run_step(
            orchestrator,
            critique_prompt,
            routing_mode="auto",
            provider_id=None,
            model=None,
            system_context=system_context,
        )
        models_used.append(f"{critique.provider}/{critique.model}")
    except Exception:
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=1,
            models_used=models_used,
            review_notes="Deep research critique unavailable; returned primary draft.",
        )

    if not _safe_budget_ok():
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=2,
            models_used=models_used,
            review_notes="Stopped after critique pass due to budget limit.",
        )

    synthesis_prompt = (
        "Synthesize a thorough, well-verified final answer by combining the initial draft "
        "and addressing every valid point from the critique.\n\n"
        f"Research question:\n{message}\n\n"
        f"Initial draft:\n{primary.reply}\n\n"
        f"Critique:\n{critique.reply}"
    )
    try:
        final_outcome = _run_step(
            orchestrator,
            synthesis_prompt,
            routing_mode="auto",
            provider_id=None,
            model=None,
            system_context=system_context,
        )
        models_used.append(f"{final_outcome.provider}/{final_outcome.model}")
        return CollaborationResult(
            outcome=final_outcome,
            collab_mode=mode,
            steps_executed=3,
            models_used=models_used,
            review_notes="Completed 3-step deep research synthesis.",
        )
    except Exception:
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=2,
            models_used=models_used,
            review_notes="Final synthesis unavailable; returned primary draft.",
        )
