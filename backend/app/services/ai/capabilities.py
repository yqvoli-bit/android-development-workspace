"""Explicit, configurable capability profiles for AI models.

Profiles are supplied through LAILU_MODEL_CAPABILITIES as JSON:
{
  "freemodel": {
    "claude-haiku-5.5": {
      "academic": 0.8,
      "coding": 0.6
    }
  }
}

Scores range from 0.0 to 1.0. Missing scores remain unknown.
No capability is inferred from a model name.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Mapping

log = logging.getLogger("lailu.ai.capabilities")

TASK_CATEGORIES = frozenset({
    "medical",
    "academic",
    "coding",
    "research",
    "creative",
    "planning",
    "general",
})


def load_capability_profiles(
    env: Mapping[str, str],
) -> dict[tuple[str, str], dict[str, float]]:
    """Parse and validate model profiles from the environment."""
    raw = env.get("LAILU_MODEL_CAPABILITIES", "")
    if not raw.strip():
        return {}

    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        log.warning("Ignoring invalid LAILU_MODEL_CAPABILITIES JSON.")
        return {}

    if not isinstance(data, dict):
        log.warning("Ignoring model capabilities: expected a JSON object.")
        return {}

    profiles: dict[tuple[str, str], dict[str, float]] = {}

    for provider_id, models in data.items():
        if not isinstance(provider_id, str) or not provider_id.strip():
            continue
        if not isinstance(models, dict):
            continue

        for model_id, scores in models.items():
            if not isinstance(model_id, str) or not model_id.strip():
                continue
            if not isinstance(scores, dict):
                continue

            valid_scores: dict[str, float] = {}

            for category, score in scores.items():
                if category not in TASK_CATEGORIES:
                    continue
                if isinstance(score, bool) or not isinstance(score, (int, float)):
                    continue
                if not 0.0 <= score <= 1.0:
                    continue

                valid_scores[category] = float(score)

            if valid_scores:
                profiles[(provider_id, model_id)] = valid_scores

    return profiles


def get_capability_score(
    profiles: Mapping[tuple[str, str], Mapping[str, float]],
    provider_id: str,
    model_id: str,
    task: str,
) -> float | None:
    """Return an explicitly configured score, or None when unknown."""
    if task not in TASK_CATEGORIES:
        return None

    model_profile = profiles.get((provider_id, model_id))
    if model_profile is None:
        return None

    return model_profile.get(task)
