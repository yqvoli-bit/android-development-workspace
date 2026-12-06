"""Multi-model collaboration modes with thorough specialist checks and no artificial limits."""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.services.ai.orchestrator import ChatOutcome, Orchestrator
from backend.app.services.ai.telemetry import check_budget_guard

COLLABORATION_MODES = ("normal", "enhanced", "deep_research", "coding_review")

CODING_REVIEW_CHECKLIST = (
    "- Bugs & logic errors: off-by-one, wrong state transitions, race conditions, bad assumptions.\n"
    "- Silent failures: bare/broad except blocks, swallowed errors, unlogged failures, hidden fallbacks.\n"
    "- Edge cases & boundaries: None/empty values, malformed payloads, huge inputs, timeouts, partial failures.\n"
    "- Security & safety: injection, path traversal, SSRF, hardcoded secrets, auth/permission gaps, unsafe defaults."
)

DEEP_RESEARCH_CHECKLIST = (
    "- Missing angles & alternative explanations.\n"
    "- Hidden assumptions, weak evidence, or overgeneralizations.\n"
    "- Counterarguments, failure modes, silent failures, and pitfalls.\n"
    "- Practical trade-offs and edge conditions."
)


@dataclass(frozen=True)
class CollaborationResult:
    outcome: ChatOutcome
    collab_mode: str
    steps_executed: int = 1
    models_used: list[str] = field(default_factory=list)
    review_notes: str = ""


def _budget_blocked() -> tuple[bool, str | None]:
    """Only block extra passes if an explicit budget guard is active and exceeded."""
    try:
        allowed, reason = check_budget_guard()
        if not allowed:
            return True, reason or "Explicit budget limit reached."
        return False, None
    except Exception:
        return False, None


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

    blocked, block_reason = _budget_blocked()
    if blocked:
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=1,
            models_used=models_used,
            review_notes=f"Skipped extra pass: {block_reason}",
        )

    if mode == "enhanced":
        review_prompt = (
            "Perform a thorough quality and accuracy review of the draft below.\n"
            "Verify technical correctness, completeness, edge cases, and clarity without "
            "dropping important substance or trimming detail.\n\n"
            f"Original request:\n{message}\n\n"
            f"Draft response:\n{primary.reply}"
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
                review_notes="Reviewed for accuracy, completeness, edge cases, and clarity.",
            )
        except Exception:
            return CollaborationResult(
                outcome=primary,
                collab_mode=mode,
                steps_executed=1,
                models_used=models_used,
                review_notes="Review pass unavailable; returned primary response.",
            )

    if mode == "coding_review":
        review_prompt = (
            "Act as a thorough principal engineer and security/reliability reviewer.\n"
            "Audit the proposed solution against every item below:\n"
            f"{CODING_REVIEW_CHECKLIST}\n\n"
            "Produce a complete, hardened solution that fixes every issue found, followed by "
            "a clear breakdown of bugs, silent failures, edge cases, and security fixes applied.\n\n"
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
                review_notes="Audited for bugs, silent failures, edge cases, and security.",
            )
        except Exception:
            return CollaborationResult(
                outcome=primary,
                collab_mode=mode,
                steps_executed=1,
                models_used=models_used,
                review_notes="Code review pass unavailable; returned primary solution.",
            )

    # deep_research: Step 2 (specialist audit) + Step 3 (full synthesis)
    critique_prompt = (
        "Act as a critical research reviewer and reliability auditor.\n"
        "Examine the initial research draft below and identify:\n"
        f"{DEEP_RESEARCH_CHECKLIST}\n"
        "Be thorough and specific so nothing is overlooked.\n\n"
        f"Research topic:\n{message}\n\n"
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
            review_notes="Deep research audit pass unavailable; returned primary draft.",
        )

    blocked, block_reason = _budget_blocked()
    if blocked:
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=2,
            models_used=models_used,
            review_notes=f"Stopped after audit pass: {block_reason}",
        )

    synthesis_prompt = (
        "Synthesize a thorough, well-structured, comprehensive final response.\n"
        "Integrate the strongest parts of the initial draft, directly resolve every bug, "
        "silent failure, edge case, counterargument, and missing angle raised in the audit, "
        "and state clear boundaries where uncertainty remains.\n\n"
        f"Research topic:\n{message}\n\n"
        f"Initial draft:\n{primary.reply}\n\n"
        f"Specialist audit:\n{critique.reply}"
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
            review_notes="Completed specialist audit and comprehensive synthesis.",
        )
    except Exception:
        return CollaborationResult(
            outcome=primary,
            collab_mode=mode,
            steps_executed=2,
            models_used=models_used,
            review_notes="Final synthesis pass unavailable; returned primary draft.",
        )
