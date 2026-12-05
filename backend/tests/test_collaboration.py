"""Tests for selective multi-model collaboration modes."""
import unittest

from backend.app.services.ai.base import AIProvider
from backend.app.services.ai.collaboration import run_collaboration
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import ProviderRegistry


class _StubProvider(AIProvider):
    id = "stub"
    display_name = "Stub"
    api_key_env = "STUB_KEY"

    def __init__(self, replies: list[str]) -> None:
        self._replies = list(replies)
        self.calls = 0
        super().__init__(
            api_key="k",
            models=("m1",),
            timeout=5,
            max_tokens=256,
            post=self._fake_post,
        )

    def _fake_post(self, url, headers, payload, timeout):
        self.calls += 1
        text = self._replies.pop(0) if self._replies else "fallback"
        return {"text": text}

    def build_request(self, message, model, *, system_context=None, history=None):
        return "https://example.invalid", {}, {"prompt": message}

    def parse_response(self, body):
        return body["text"]


class CollaborationTests(unittest.TestCase):
    def test_normal_mode_runs_single_call(self):
        provider = _StubProvider(["Direct answer"])
        orch = Orchestrator(ProviderRegistry([provider]))
        res = run_collaboration(orch, "Hi", collab_mode="normal")
        self.assertEqual(res.steps_executed, 1)
        self.assertEqual(res.outcome.reply, "Direct answer")
        self.assertEqual(provider.calls, 1)

    def test_enhanced_mode_runs_draft_and_review(self):
        provider = _StubProvider(["Initial draft", "Improved final answer"])
        orch = Orchestrator(ProviderRegistry([provider]))
        res = run_collaboration(orch, "Explain SIADH", collab_mode="enhanced")
        self.assertEqual(res.steps_executed, 2)
        self.assertEqual(res.outcome.reply, "Improved final answer")
        self.assertEqual(len(res.models_used), 2)

    def test_deep_research_runs_three_steps(self):
        provider = _StubProvider(["Draft", "Critique", "Verified synthesis"])
        orch = Orchestrator(ProviderRegistry([provider]))
        res = run_collaboration(orch, "Compare treatments", collab_mode="deep_research")
        self.assertEqual(res.steps_executed, 3)
        self.assertEqual(res.outcome.reply, "Verified synthesis")

    def test_coding_review_runs_solution_and_review(self):
        provider = _StubProvider(["def f(): pass", "def f(): return True"])
        orch = Orchestrator(ProviderRegistry([provider]))
        res = run_collaboration(orch, "Write helper", collab_mode="coding_review")
        self.assertEqual(res.steps_executed, 2)
        self.assertEqual(res.outcome.reply, "def f(): return True")


if __name__ == "__main__":
    unittest.main()


class ChatServiceCollaborationTests(unittest.TestCase):
    def test_get_reply_supports_enhanced_collab_mode(self):
        from backend.app.services.chat_service import get_reply

        provider = _StubProvider(["Draft answer", "Reviewed final answer"])
        orch = Orchestrator(ProviderRegistry([provider]))
        resp = get_reply(
            "Explain central pontine myelinolysis",
            mode="auto",
            orchestrator=orch,
            collab_mode="enhanced",
        )
        self.assertEqual(resp.reply, "Reviewed final answer")
        self.assertIn("Draft reviewed and refined", resp.selection_reason)
