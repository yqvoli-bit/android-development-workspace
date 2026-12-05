"""Tests for orchestrator circuit breaker and fallback tracking."""
import unittest

from backend.app.services.ai.base import AIProvider, ProviderError
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import ProviderRegistry


class _FlakyProvider(AIProvider):
    id = "flaky"
    display_name = "Flaky"
    api_key_env = "FLAKY_KEY"

    def __init__(self, *, fail_kind: str = "timeout") -> None:
        super().__init__(api_key="k", models=("m1",), timeout=5, max_tokens=128)
        self.fail_kind = fail_kind
        self.calls = 0
        self.should_fail = True

    def build_request(self, message, model, *, system_context=None, history=None):
        return "https://example.invalid", {}, {}

    def parse_response(self, body):
        return "ok"

    def generate(self, message, model, *, system_context=None, history=None):
        self.calls += 1
        if self.should_fail:
            raise ProviderError(self.fail_kind, self.id)
        return super().generate(message, model, system_context=system_context, history=history)


class _HealthyBackup(AIProvider):
    id = "backup"
    display_name = "Backup"
    api_key_env = "BACKUP_KEY"

    def __init__(self) -> None:
        super().__init__(
            api_key="k2",
            models=("m2",),
            timeout=5,
            max_tokens=128,
            post=lambda url, h, p, t: {"ok": True},
        )

    def build_request(self, message, model, *, system_context=None, history=None):
        return "https://example.invalid", {}, {}

    def parse_response(self, body):
        return "Backup succeeded"


class CircuitBreakerTests(unittest.TestCase):
    def test_circuit_breaker_opens_after_threshold_and_skips_provider(self):
        flaky = _FlakyProvider(fail_kind="timeout")
        backup = _HealthyBackup()
        orch = Orchestrator(
            ProviderRegistry([flaky, backup]),
            cooldown_seconds=60.0,
            circuit_breaker_threshold=3,
        )

        for _ in range(3):
            outcome = orch.chat("Hello", mode="auto")
            self.assertEqual(outcome.provider, "backup")
            self.assertTrue(outcome.is_fallback)
            self.assertIn("Fallback after flaky failed", outcome.selection_reason)

        self.assertEqual(flaky.calls, 3)
        self.assertIn("flaky", orch._cooldowns)

        # 4th call should skip flaky completely because circuit is open.
        outcome = orch.chat("Hello again", mode="auto")
        self.assertEqual(outcome.provider, "backup")
        self.assertEqual(flaky.calls, 3)

    def test_auth_error_raises_immediately_without_fallback(self):
        flaky = _FlakyProvider(fail_kind="auth")
        backup = _HealthyBackup()
        orch = Orchestrator(ProviderRegistry([flaky, backup]), cooldown_seconds=60.0)

        with self.assertRaises(ProviderError) as ctx:
            orch.chat("Hello", mode="auto")
        self.assertEqual(ctx.exception.kind, "auth")
        self.assertEqual(flaky.calls, 1)

    def test_primary_success_sets_is_fallback_false(self):
        backup = _HealthyBackup()
        orch = Orchestrator(ProviderRegistry([backup]), cooldown_seconds=60.0)
        outcome = orch.chat("Hello", mode="auto")
        self.assertFalse(outcome.is_fallback)
        self.assertEqual(outcome.provider, "backup")


if __name__ == "__main__":
    unittest.main()
