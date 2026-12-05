"""Local SQLite token tracking, cost estimation, and budget protection for Lailu."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from backend.app.services.memory.database import get_connection

# Conservative per-1M-token pricing (input, output) in USD for cost estimation.
# Free-tier models default to 0.0 unless a paid model is configured.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.0, 0.0),
    "gemini-3.8-flash": (0.0, 0.0),
    "gemini-3.1-pro": (2.0, 12.0),
    "claude-haiku-5.5": (1.0, 5.0),
    "deepseek-chat": (0.15, 0.60),
    "gpt-5.6-luna": (0.20, 1.20),
}


def init_telemetry_table() -> None:
    """Create the ai_usage_log table if it does not exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_usage_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                task_category TEXT DEFAULT 'general',
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'ok',
                error_kind TEXT DEFAULT '',
                is_fallback INTEGER NOT NULL DEFAULT 0,
                cache_hit INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


def estimate_tokens(text: str | None) -> int:
    """Conservative local token estimate (~4 chars per token) with zero dependencies."""
    if not text:
        return 0
    cleaned = text.strip()
    if not cleaned:
        return 0
    return max(1, (len(cleaned) + 3) // 4)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD cost for a call; returns 0.0 for free or unpriced models."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.0, 0.0))
    cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
    return round(cost, 6)


def record_usage(
    *,
    provider: str,
    model: str,
    task_category: str = "general",
    input_tokens: int = 0,
    output_tokens: int = 0,
    latency_ms: int = 0,
    status: str = "ok",
    error_kind: str = "",
    is_fallback: bool = False,
    cache_hit: bool = False,
    estimated_cost_usd: float | None = None,
) -> None:
    """Persist a single AI call record to SQLite."""
    init_telemetry_table()
    cost = (
        estimated_cost_usd
        if estimated_cost_usd is not None
        else estimate_cost_usd(model, input_tokens, output_tokens)
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO ai_usage_log (
                created_at, provider, model, task_category,
                input_tokens, output_tokens, estimated_cost_usd,
                latency_ms, status, error_kind, is_fallback, cache_hit
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now_iso,
                provider,
                model,
                task_category or "general",
                int(input_tokens),
                int(output_tokens),
                float(cost),
                int(latency_ms),
                status,
                error_kind or "",
                1 if is_fallback else 0,
                1 if cache_hit else 0,
            ),
        )
        conn.commit()


def _parse_optional_float(env_name: str) -> float | None:
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def _parse_optional_int(env_name: str) -> int | None:
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return None
    try:
        val = int(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def check_budget_guard() -> tuple[bool, str | None]:
    """Check daily/monthly USD budgets and daily request limits.

    Returns (allowed, reason). Never blocks unless a limit is explicitly set.
    """
    daily_budget = _parse_optional_float("LAILU_DAILY_BUDGET_USD")
    monthly_budget = _parse_optional_float("LAILU_MONTHLY_BUDGET_USD")
    daily_req_limit = _parse_optional_int("LAILU_DAILY_REQUEST_LIMIT")

    if daily_budget is None and monthly_budget is None and daily_req_limit is None:
        return True, None

    init_telemetry_table()
    now = datetime.now(timezone.utc)
    day_prefix = now.strftime("%Y-%m-%d")
    month_prefix = now.strftime("%Y-%m")

    with get_connection() as conn:
        day_row = conn.execute(
            """
            SELECT COUNT(*), COALESCE(SUM(estimated_cost_usd), 0.0)
            FROM ai_usage_log
            WHERE created_at LIKE ? AND status = 'ok'
            """,
            (f"{day_prefix}%",),
        ).fetchone()
        month_row = conn.execute(
            """
            SELECT COALESCE(SUM(estimated_cost_usd), 0.0)
            FROM ai_usage_log
            WHERE created_at LIKE ? AND status = 'ok'
            """,
            (f"{month_prefix}%",),
        ).fetchone()

    day_reqs = int(day_row[0]) if day_row else 0
    day_cost = float(day_row[1]) if day_row else 0.0
    month_cost = float(month_row[0]) if month_row else 0.0

    if daily_req_limit is not None and day_reqs >= daily_req_limit:
        return False, f"Daily request limit reached ({day_reqs}/{daily_req_limit})."
    if daily_budget is not None and day_cost >= daily_budget:
        return False, f"Daily budget limit reached (${day_cost:.4f}/${daily_budget:.4f})."
    if monthly_budget is not None and month_cost >= monthly_budget:
        return False, f"Monthly budget limit reached (${month_cost:.4f}/${monthly_budget:.4f})."

    return True, None


def get_usage_summary() -> dict[str, Any]:
    """Return aggregated usage metrics for the Lailu AI Usage Dashboard."""
    init_telemetry_table()
    with get_connection() as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_requests,
                COALESCE(SUM(input_tokens), 0) AS total_input_tokens,
                COALESCE(SUM(output_tokens), 0) AS total_output_tokens,
                COALESCE(SUM(estimated_cost_usd), 0.0) AS total_cost_usd,
                COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms,
                COALESCE(SUM(CASE WHEN status != 'ok' THEN 1 ELSE 0 END), 0) AS error_count,
                COALESCE(SUM(CASE WHEN is_fallback = 1 THEN 1 ELSE 0 END), 0) AS fallback_count,
                COALESCE(SUM(CASE WHEN cache_hit = 1 THEN 1 ELSE 0 END), 0) AS cache_hits
            FROM ai_usage_log
            """
        ).fetchone()

        by_provider_rows = conn.execute(
            """
            SELECT provider, COUNT(*), COALESCE(SUM(input_tokens + output_tokens), 0), COALESCE(SUM(estimated_cost_usd), 0.0)
            FROM ai_usage_log
            GROUP BY provider
            ORDER BY COUNT(*) DESC
            """
        ).fetchall()

    total_reqs = int(totals[0]) if totals else 0
    return {
        "total_requests": total_reqs,
        "total_input_tokens": int(totals[1]) if totals else 0,
        "total_output_tokens": int(totals[2]) if totals else 0,
        "total_cost_usd": round(float(totals[3]), 6) if totals else 0.0,
        "avg_latency_ms": round(float(totals[4]), 1) if totals else 0.0,
        "error_count": int(totals[5]) if totals else 0,
        "fallback_count": int(totals[6]) if totals else 0,
        "cache_hits": int(totals[7]) if totals else 0,
        "providers": [
            {
                "provider": r[0],
                "requests": int(r[1]),
                "tokens": int(r[2]),
                "cost_usd": round(float(r[3]), 6),
            }
            for r in by_provider_rows
        ],
    }
