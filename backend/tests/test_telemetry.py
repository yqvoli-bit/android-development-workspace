"""Tests for local SQLite token tracking, budget protection, and usage route."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.routes import ai as ai_routes
from backend.app.services.ai import telemetry
from backend.app.services.memory import database


class TelemetryTests(unittest.TestCase):
    def test_token_and_cost_estimation(self):
        self.assertEqual(telemetry.estimate_tokens(""), 0)
        self.assertEqual(telemetry.estimate_tokens("Hello world!"), 3)
        self.assertEqual(telemetry.estimate_cost_usd("gemini-3.5-flash-lite", 1000, 500), 0.0)
        self.assertGreater(telemetry.estimate_cost_usd("claude-haiku-5.5", 10000, 5000), 0.0)

    def test_record_usage_and_summary(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "telemetry.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                telemetry.record_usage(
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    task_category="medical",
                    input_tokens=120,
                    output_tokens=80,
                    latency_ms=420,
                    status="ok",
                )
                telemetry.record_usage(
                    provider="groq",
                    model="llama-3.3-70b",
                    task_category="coding",
                    input_tokens=200,
                    output_tokens=150,
                    latency_ms=180,
                    status="ok",
                    is_fallback=True,
                )
                summary = telemetry.get_usage_summary()

            self.assertEqual(summary["total_requests"], 2)
            self.assertEqual(summary["total_input_tokens"], 320)
            self.assertEqual(summary["total_output_tokens"], 230)
            self.assertEqual(summary["fallback_count"], 1)
            self.assertEqual(len(summary["providers"]), 2)

    def test_budget_guard_blocks_when_daily_limit_exceeded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "budget.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                telemetry.record_usage(
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    input_tokens=100,
                    output_tokens=50,
                    status="ok",
                )
                with mock.patch.dict(os.environ, {"LAILU_DAILY_REQUEST_LIMIT": "1"}):
                    allowed, reason = telemetry.check_budget_guard()
                    self.assertFalse(allowed)
                    self.assertIn("Daily request limit reached", reason)

    def test_usage_route_returns_summary_and_budget(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "usage_route.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                telemetry.record_usage(
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    input_tokens=50,
                    output_tokens=25,
                    status="ok",
                )
                data = ai_routes.usage()

            self.assertEqual(data["total_requests"], 1)
            self.assertTrue(data["budget_allowed"])
            self.assertIsNone(data["budget_message"])


if __name__ == "__main__":
    unittest.main()
