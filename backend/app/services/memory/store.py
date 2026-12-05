"""Long-term memory storage, duplicate detection and expiry handling."""

import re
from datetime import datetime, timezone
from uuid import uuid4

from backend.app.services.memory.database import get_connection

VALID_CATEGORIES = {
    "personal",
    "preference",
    "goal",
    "project",
    "other",
}

_UNSET = object()


def now():
    return datetime.now(timezone.utc).isoformat()


def _normalise_expiry(value):
    if value is None:
        return None

    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Expiry must be a valid ISO date/time") from exc

    if not isinstance(value, datetime):
        raise ValueError("Expiry must be a valid date/time")

    if value.tzinfo is None:
        raise ValueError("Expiry must include a timezone")

    return value.astimezone(timezone.utc).isoformat()


def _tokens(content):
    return {
        token.casefold()
        for token in re.findall(r"\w+", content, flags=re.UNICODE)
        if len(token) > 1
    }


def find_duplicate_memory(content, threshold=0.80):
    """Return the closest existing memory when similarity is high."""
    content = content.strip()
    if not content:
        return None

    candidate = _tokens(content)
    if not candidate:
        return None

    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, category, content, is_confirmed FROM memories"
        ).fetchall()

    best = None
    best_score = 0.0

    for row in rows:
        existing = _tokens(row["content"])
        if not existing:
            continue

        if content.casefold() == row["content"].strip().casefold():
            score = 1.0
        else:
            score = len(candidate & existing) / len(candidate | existing)

        if score > best_score:
            best_score = score
            best = dict(row)

    if best is None or best_score < threshold:
        return None

    best["similarity"] = round(best_score, 3)
    return best


def add_memory(
    category,
    content,
    source="user",
    is_confirmed=False,
    is_pinned=False,
    expires_at=None,
):
    category = category.strip().lower()
    content = content.strip()

    if category not in VALID_CATEGORIES:
        raise ValueError("Invalid memory category")
    if not content or len(content) > 2000:
        raise ValueError("Memory must contain 1–2000 characters")

    expiry = _normalise_expiry(expires_at)
    memory_id = str(uuid4())
    timestamp = now()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO memories (
                id, category, content, source,
                is_confirmed, is_pinned,
                created_at, updated_at, expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                category,
                content,
                source,
                int(is_confirmed),
                int(is_pinned),
                timestamp,
                timestamp,
                expiry,
            ),
        )

    return get_memory(memory_id)


def list_memories(category=None):
    with get_connection() as connection:
        if category:
            rows = connection.execute(
                """
                SELECT * FROM memories
                WHERE category = ?
                ORDER BY is_pinned DESC, updated_at DESC
                """,
                (category,),
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT * FROM memories
                ORDER BY is_pinned DESC, updated_at DESC
                """
            ).fetchall()

    return [dict(row) for row in rows]


def get_memory(memory_id):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()

    return dict(row) if row else None


def update_memory(
    memory_id,
    category=None,
    content=None,
    is_pinned=None,
    is_confirmed=None,
    expires_at=_UNSET,
):
    current = get_memory(memory_id)
    if not current:
        return None

    category = (
        category.strip().lower()
        if category is not None
        else current["category"]
    )
    content = (
        content.strip()
        if content is not None
        else current["content"]
    )

    if category not in VALID_CATEGORIES:
        raise ValueError("Invalid memory category")
    if not content or len(content) > 2000:
        raise ValueError("Memory must contain 1–2000 characters")

    pinned = (
        int(is_pinned)
        if is_pinned is not None
        else current["is_pinned"]
    )
    confirmed = (
        int(is_confirmed)
        if is_confirmed is not None
        else current["is_confirmed"]
    )

    expiry = (
        _normalise_expiry(expires_at)
        if expires_at is not _UNSET
        else current.get("expires_at")
    )

    with get_connection() as connection:
        connection.execute(
            """
            UPDATE memories
            SET category = ?, content = ?,
                is_pinned = ?, is_confirmed = ?,
                expires_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                category,
                content,
                pinned,
                confirmed,
                expiry,
                now(),
                memory_id,
            ),
        )

    return get_memory(memory_id)


def search_memories(query):
    """Search confirmed, non-expired memories only."""
    query = query.strip()
    if not query:
        return []

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM memories
            WHERE content LIKE ?
              AND is_confirmed = 1
              AND (expires_at IS NULL OR expires_at > ?)
            ORDER BY is_pinned DESC, updated_at DESC
            """,
            (f"%{query}%", now()),
        ).fetchall()

    return [dict(row) for row in rows]


def delete_memory(memory_id):
    with get_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM memories WHERE id = ?",
            (memory_id,),
        )

    return cursor.rowcount > 0
