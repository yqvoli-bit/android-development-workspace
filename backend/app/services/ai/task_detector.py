"""Deterministic, local task classification for Lailu."""
from __future__ import annotations

from dataclasses import dataclass
import re


TASK_KEYWORDS = {
    "medical": (
        "diagnosis", "symptom", "symptoms", "disease", "treatment",
        "medicine", "medication", "clinical", "patient", "pathology",
        "pharmacology", "anatomy", "physiology", "surgery", "doctor",
        "medical", "differential diagnosis", "investigation",
    ),
    "academic": (
        "explain", "study", "exam", "examination", "homework",
        "assignment", "lecture", "chapter", "theory", "definition",
        "essay", "summarize", "revision", "learn", "question paper",
    ),
    "coding": (
        "python", "javascript", "programming", "code", "coding",
        "debug", "debugging", "function", "class", "api", "database",
        "compiler", "syntax", "script", "terminal", "software",
        "html", "css", "git", "error message", "stack trace",
    ),
    "research": (
        "research", "literature review", "paper", "journal",
        "citation", "references", "methodology", "sample size",
        "hypothesis", "systematic review", "meta-analysis",
        "evidence", "survey", "study design",
    ),
    "creative": (
        "write a story", "poem", "poetry", "creative writing",
        "fiction", "character", "dialogue", "brainstorm",
        "slogan", "scriptwriting", "lyrics", "creative story",
    ),
    "planning": (
        "plan", "schedule", "organize", "organise", "itinerary",
        "budget", "reminder", "deadline", "routine", "roadmap",
        "timeline", "trip", "travel plan", "task list",
    ),
}

@dataclass(frozen=True)
class TaskDetection:
    category: str
    confidence: float
    reason: str


def detect_task(message: str) -> TaskDetection:
    """Classify a message using keyword evidence, without network access."""
    text = re.sub(r"\s+", " ", (message or "").lower()).strip()

    if not text:
        return TaskDetection("general", 0.0, "Empty message; using general mode.")

    scores: dict[str, int] = {}

    for category, keywords in TASK_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            if re.search(
                r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", text
            ):
                score += 2 if " " in keyword else 1
        if score:
            scores[category] = score

    if not scores:
        return TaskDetection(
            "general", 0.25, "No clear task-specific indicators."
        )

    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    winner, winning_score = ordered[0]
    second_score = ordered[1][1] if len(ordered) > 1 else 0

    if winning_score < 2:
        return TaskDetection(
            "general", 0.35, "Insufficient evidence for a specific task."
        )

    if second_score and winning_score - second_score < 2:
        return TaskDetection(
            "general", 0.40, "The message spans multiple task categories."
        )

    confidence = min(
        0.95,
        0.55 + (winning_score * 0.06)
        + (0.10 if winning_score > second_score else 0),
    )

    return TaskDetection(
        winner,
        round(confidence, 2),
        f"Detected {winner} indicators in the message.",
    )
