"""Tests for multi-turn conversation history and HTTP 402 billing fallback."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.routes import chat as chat_routes
from backend.app.schemas import ChatRequest, ChatResponse
from backend.app.services.ai.base import AIProvider, ProviderError, _kind_for_status
from backend.app.services.ai.free_model import FreeModelProvider
from backend.app.services.ai.gemini import GeminiProvider
from backend.app.services.ai.openrouter import OpenRouterProvider
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import ProviderRegistry
from backend.app.services.memory import database


class _BillingFailingProvider(AIProvider):
    id = "freemodel"
    display_name = "FreeModel"
    api_key_env = "FREEMODEL_API_KEY"

    def build_request(self, message, model, *, system_context=None, history=None):
        return "https://example.invalid", {}, {}

    def parse_response(self, body):
        return "never"

    def generate(self, message, model, *, system_context=None, history=None):
        raise ProviderError("billing", self.id)


class _WorkingFallbackProvider(AIProvider):
    id = "gemini"
    display_name = "Google Gemini"
    api_key_env = "GEMINI_API_KEY"

    def build_request(self, message, model, *, system_context=None, history=None):
        return "https://example.invalid", {}, {}

    def parse_response(self, body):
        return "Fallback reply worked."


class MultiTurnAndFallbackTests(unittest.TestCase):
    def test_gemini_formats_multiturn_history(self):
        provider = GeminiProvider(api_key="test-key", models=("gemini-3.5-flash-lite",), timeout=10, max_tokens=256)
        _, _, payload = provider.build_request(
            "Explain point 2",
            "gemini-3.5-flash-lite",
            history=[
                {"role": "user", "content": "List 2 causes of hyponatremia"},
                {"role": "assistant", "content": "1. SIADH. 2. Diuretics."},
            ],
        )
        roles = [turn["role"] for turn in payload["contents"]]
        self.assertEqual(roles, ["user", "model", "user"])
        self.assertEqual(payload["contents"][-1]["parts"][0]["text"], "Explain point 2")

    def test_freemodel_and_openrouter_format_multiturn_history(self):
        history = [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello!"},
        ]
        fm = FreeModelProvider(api_key="k", models=("claude-haiku-5.5",), timeout=10, max_tokens=256)
        _, _, fm_payload = fm.build_request("Next question", "claude-haiku-5.5", history=history)
        self.assertEqual([m["role"] for m in fm_payload["messages"]], ["user", "assistant", "user"])

        orr = OpenRouterProvider(api_key="k", models=("test/model",), timeout=10, max_tokens=256)
        _, _, or_payload = orr.build_request("Next question", "test/model", system_context="Sys", history=history)
        self.assertEqual([m["role"] for m in or_payload["messages"]], ["system", "user", "assistant", "user"])

    def test_http_402_maps_to_transient_billing_and_falls_back(self):
        self.assertEqual(_kind_for_status(402), "billing")
        self.assertTrue(ProviderError("billing", "freemodel").transient)

        failing = _BillingFailingProvider(api_key="k1", models=("m1",), timeout=10, max_tokens=256)
        backup = _WorkingFallbackProvider(
            api_key="k2",
            models=("m2",),
            timeout=10,
            max_tokens=256,
            post=lambda url, h, p, t: {"ok": True},
        )
        orch = Orchestrator(ProviderRegistry([failing, backup]), cooldown_seconds=60.0)
        outcome = orch.chat("Hello", mode="auto")
        self.assertEqual(outcome.provider, "gemini")
        self.assertEqual(outcome.reply, "Fallback reply worked.")
        self.assertIn("freemodel", orch._cooldowns)

    def test_chat_route_passes_prior_turns_on_followup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "test_multiturn.db"
            captured = []

            def fake_get_reply(message, *, mode, provider, model, system_context=None, images=None, history=None, collab_mode="normal"):
                captured.append(history)
                return ChatResponse(
                    reply=f"Echo: {message}",
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    is_demo=False,
                    mode=mode,
                )

            with mock.patch.object(database, "DATABASE_PATH", db_file):
                database.init_database()
                with mock.patch("backend.app.routes.chat.get_reply", side_effect=fake_get_reply):
                    first = chat_routes.chat(ChatRequest(message="What is SIADH?"))
                    second = chat_routes.chat(
                        ChatRequest(message="Explain its diagnosis", conversation_id=first.conversation_id)
                    )

            self.assertEqual(first.conversation_id, second.conversation_id)
            self.assertIsNone(captured[0])
            self.assertEqual(len(captured[1]), 2)
            self.assertEqual(captured[1][0]["role"], "user")
            self.assertEqual(captured[1][0]["content"], "What is SIADH?")
            self.assertEqual(captured[1][1]["role"], "assistant")
            self.assertIn("Echo: What is SIADH?", captured[1][1]["content"])


if __name__ == "__main__":
    unittest.main()
