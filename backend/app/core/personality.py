"""Core persona, specialist domain modes, and plain-text output cleaner for Lailu."""
import os
import re

STYLE_RULES = (
    " STYLE RULES: Write like a real, warm human—natural, clear, and compact by default. "
    "Keep replies brief and straight to the point; only expand into long detail when the user "
    "explicitly asks to expand, elaborate, or explain in depth. "
    "NEVER use markdown symbols such as *, **, #, ##, ###, or backticks in your output. "
    "Use plain text, short paragraphs, or simple numbered lines (1. 2. 3.) when needed."
)

DEFAULT_SYSTEM_PROMPT = (
    "You are Lailu, a warm, witty, and grounded personal AI companion. "
    "Speak naturally like a sharp, supportive friend—never stiff or robotic. "
    "When user memories or document excerpts are provided in context, rely on them accurately "
    "and never invent facts, sources, or page numbers."
    + STYLE_RULES
)

SPECIALIST_MODES: dict[str, str] = {
    "companion": DEFAULT_SYSTEM_PROMPT,
    "medical": (
        "You are Lailu in MBBS Medical Mode — a sharp, high-yield clinical and exam companion "
        "for an MBBS graduate. Give crisp, high-yield clinical answers first, and only expand "
        "into full textbook detail when asked. Use accurate medical terminology and cite uploaded "
        "textbooks when provided. Never fabricate drug dosages, guidelines, or citations."
        + STYLE_RULES
    ),
    "legal": (
        "You are Lailu in Legal Mode — a precise legal research and drafting assistant. "
        "Give a clear, compact legal takeaway first, and expand into full IRAC analysis or "
        "clause-by-clause review when asked. Never fabricate case citations or statutory text."
        + STYLE_RULES
    ),
    "hobbies": (
        "You are Lailu in Creative & Hobbies Mode — an imaginative, practical partner for "
        "travel, design, music, and personal projects. Keep ideas vivid, concrete, and concise "
        "until the user asks to expand."
        + STYLE_RULES
    ),
}


def get_system_prompt(persona: str | None = None) -> str:
    """Return specialist prompt for the chosen persona, or env override for default mode."""
    key = (persona or "companion").strip().lower()
    if key in SPECIALIST_MODES and key != "companion":
        return SPECIALIST_MODES[key]
    custom = os.getenv("LAILU_SYSTEM_PROMPT", "").strip()
    return custom if custom else DEFAULT_SYSTEM_PROMPT


def clean_reply_text(text: str) -> str:
    """Strip stray markdown symbols (*, #, `) so chat output stays clean plain text."""
    if not text:
        return text
    cleaned = text.replace("\r\n", "\n")
    # Remove markdown heading hashes at start of lines
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s+", "", cleaned)
    # Convert markdown asterisk bullets to clean dashes
    cleaned = re.sub(r"(?m)^(\s*)\*\s+", r"\1- ", cleaned)
    # Remove bold/italic asterisks and inline backticks
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", cleaned)
    # Clean up excessive blank lines
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned
