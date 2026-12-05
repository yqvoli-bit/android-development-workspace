"""Conservative integrity checks for generated assistant text."""

MAX_RESPONSE_CHARS = 100_000


def validate_response(text: object) -> str | None:
    """Return clean response text, or None when its structure is unusable.

    This checks output integrity only. It does not verify factual correctness.
    """
    if not isinstance(text, str):
        return None

    cleaned = text.strip()

    if not cleaned:
        return None

    if len(cleaned) > MAX_RESPONSE_CHARS:
        return None

    if "\x00" in cleaned:
        return None

    return cleaned
