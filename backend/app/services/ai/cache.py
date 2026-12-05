"""Privacy-scoped, freshness-aware local SQLite response cache for Lailu."""
from __future__ import annotations

import hashlib
import os
import re
import time
from typing import Any

from backend.app.services.memory.database import get_connection

DEFAULT_CACHE_TTL_SECONDS = 86400  # 24 hours

FRESHNESS_KEYWORDS = (
    "today",
    "tonight",
    "tomorrow",
    "yesterday",
    "right now",
    "currently",
    "latest",
    "recent",
    "news",
    "weather",
    "price",
    "stock",
    "score",
    "live",
    "breaking",
)


def init_cache_table() -> None:
    """Create the ai_response_cache table if it does not exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_response_cache (
                cache_key TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                reply TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                hit_count INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


def get_cache_ttl() -> int:
    raw = os.getenv("LAILU_CACHE_TTL_SECONDS", "").strip()
    if raw:
        try:
            val = int(raw)
            if val >= 60:
                return val
        except ValueError:
            pass
    return DEFAULT_CACHE_TTL_SECONDS


def is_cacheable(
    message: str,
    *,
    is_private: bool = False,
    has_history: bool = False,
    has_images: bool = False,
) -> bool:
    """Return True only when a query is safe and appropriate to cache."""
    if is_private or has_history or has_images:
        return False
    text = (message or "").strip().casefold()
    if len(text) < 4:
        return False
    for kw in FRESHNESS_KEYWORDS:
        if re.search(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", text):
            return False
    return True


def build_cache_key(
    message: str,
    *,
    scope: str = "default",
    mode: str = "auto",
    provider: str | None = None,
    model: str | None = None,
    system_context: str | None = None,
) -> str:
    """Create a deterministic SHA-256 key scoped by user/mode/context."""
    normalized_msg = " ".join((message or "").strip().split()).casefold()
    normalized_ctx = " ".join((system_context or "").strip().split())
    raw = "|".join(
        [
            scope or "default",
            mode or "auto",
            provider or "",
            model or "",
            normalized_ctx,
            normalized_msg,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_response(cache_key: str, *, now: float | None = None) -> dict[str, Any] | None:
    """Return a valid non-expired cached reply, or None."""
    init_cache_table()
    current = now if now is not None else time.time()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT provider, model, reply, expires_at
            FROM ai_response_cache
            WHERE cache_key = ?
            """,
            (cache_key,),
        ).fetchone()
        if not row:
            return None
        provider, model, reply, expires_at = row
        if float(expires_at) <= current:
            conn.execute("DELETE FROM ai_response_cache WHERE cache_key = ?", (cache_key,))
            conn.commit()
            return None
        conn.execute(
            "UPDATE ai_response_cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
            (cache_key,),
        )
        conn.commit()
        return {"provider": provider, "model": model, "reply": reply}


def set_cached_response(
    cache_key: str,
    *,
    provider: str,
    model: str,
    reply: str,
    ttl_seconds: int | None = None,
    now: float | None = None,
) -> None:
    """Store a response in SQLite with an expiration timestamp."""
    init_cache_table()
    current = now if now is not None else time.time()
    ttl = ttl_seconds if ttl_seconds is not None else get_cache_ttl()
    expires_at = current + max(1, ttl)
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO ai_response_cache (cache_key, provider, model, reply, created_at, expires_at, hit_count)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(cache_key) DO UPDATE SET
                provider = excluded.provider,
                model = excluded.model,
                reply = excluded.reply,
                created_at = excluded.created_at,
                expires_at = excluded.expires_at
            """,
            (cache_key, provider, model, reply, current, expires_at),
        )
        conn.commit()
