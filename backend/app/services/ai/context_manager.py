"""Token-aware conversation history compaction for Lailu."""
from __future__ import annotations

import os
from typing import Mapping, Sequence

from backend.app.services.ai.telemetry import estimate_tokens

DEFAULT_MAX_CONTEXT_TOKENS = 6000
DEFAULT_KEEP_RECENT_TURNS = 4


def get_max_context_tokens() -> int:
    raw = os.getenv("LAILU_MAX_CONTEXT_TOKENS", "").strip()
    if raw:
        try:
            val = int(raw)
            if val >= 512:
                return val
        except ValueError:
            pass
    return DEFAULT_MAX_CONTEXT_TOKENS


def _summarize_older_turns(turns: Sequence[Mapping[str, str]], max_chars: int = 1200) -> str:
    """Build a compact local summary of older turns without calling a cloud LLM."""
    lines: list[str] = ["Earlier conversation summary:"]
    used = len(lines[0])
    for turn in turns:
        role = "User" if turn.get("role") == "user" else "Lailu"
        content = " ".join(str(turn.get("content") or "").split())
        if not content:
            continue
        snippet = content[:180] + ("..." if len(content) > 180 else "")
        entry = f"- {role}: {snippet}"
        if used + len(entry) + 1 > max_chars:
            lines.append("- (earlier turns omitted for brevity)")
            break
        lines.append(entry)
        used += len(entry) + 1
    return "\n".join(lines)


def compact_history(
    history: Sequence[Mapping[str, str]] | None,
    *,
    message: str,
    system_context: str | None = None,
    max_tokens: int | None = None,
    keep_recent: int = DEFAULT_KEEP_RECENT_TURNS,
) -> tuple[list[dict[str, str]], bool]:
    """Fit conversation history within the token budget.

    Returns (compacted_history, was_compacted).
    """
    if not history:
        return [], False

    cleaned = [
        {"role": str(t["role"]), "content": str(t.get("content") or "").strip()}
        for t in history
        if t.get("role") in ("user", "assistant") and str(t.get("content") or "").strip()
    ]
    if not cleaned:
        return [], False

    budget = max_tokens if max_tokens is not None else get_max_context_tokens()
    base_tokens = estimate_tokens(message) + estimate_tokens(system_context)
    history_tokens = sum(estimate_tokens(t["content"]) for t in cleaned)

    if base_tokens + history_tokens <= budget:
        return cleaned, False

    available_for_history = max(256, budget - base_tokens)

    # Split into older turns to summarize and recent turns to preserve verbatim.
    recent = list(cleaned[-keep_recent:]) if keep_recent > 0 else []
    older = list(cleaned[:-keep_recent]) if keep_recent > 0 else list(cleaned)

    result: list[dict[str, str]] = []
    if older:
        summary_text = _summarize_older_turns(older)
        result.append({"role": "user", "content": summary_text})

    # Add recent turns from newest backward until the budget is met.
    kept_recent: list[dict[str, str]] = []
    used_tokens = sum(estimate_tokens(t["content"]) for t in result)
    for turn in reversed(recent):
        t_tokens = estimate_tokens(turn["content"])
        if used_tokens + t_tokens <= available_for_history:
            kept_recent.append(turn)
            used_tokens += t_tokens
        else:
            # Trim this turn if it is the only recent turn we can fit.
            remaining_chars = max(120, (available_for_history - used_tokens) * 4)
            if not kept_recent and remaining_chars >= 120:
                kept_recent.append(
                    {"role": turn["role"], "content": turn["content"][:remaining_chars] + "..."}
                )
            break

    result.extend(reversed(kept_recent))
    return result, True
