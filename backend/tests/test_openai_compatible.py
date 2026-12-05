"""Tests for reusable OpenAI-compatible adapters (Groq and Local llama.cpp)."""
import unittest

from backend.app.services.ai.base import ProviderError
from backend.app.services.ai.openai_compatible import GroqProvider, LocalLLMProvider


class OpenAICompatibleTests(unittest.TestCase):
    def test_groq_builds_multiturn_request_and_parses_reply(self):
        captured = {}

        def fake_post(url, headers, payload, timeout):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            return {"choices": [{"message": {"content": "Groq reply"}}]}

        provider = GroqProvider(
            api_key="gsk_test_key",
            models=("llama-3.3-70b-versatile",),
            timeout=15.0,
            max_tokens=512,
            post=fake_post,
        )
        reply = provider.generate(
            "Explain point 2",
            "llama-3.3-70b-versatile",
            system_context="Be concise.",
            history=[
                {"role": "user", "content": "List 2 causes"},
                {"role": "assistant", "content": "1. A. 2. B."},
            ],
        )

        self.assertEqual(reply.text, "Groq reply")
        self.assertEqual(reply.provider, "groq")
        self.assertEqual(captured["url"], "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer gsk_test_key")
        roles = [m["role"] for m in captured["payload"]["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])

    def test_local_llm_uses_configured_url_without_auth_header(self):
        captured = {}

        def fake_post(url, headers, payload, timeout):
            captured["url"] = url
            captured["headers"] = headers
            return {"choices": [{"message": {"content": "Offline local reply"}}]}

        provider = LocalLLMProvider(
            api_key="http://127.0.0.1:8080/v1",
            models=("qwen2.5-1.5b-instruct",),
            timeout=30.0,
            max_tokens=256,
            post=fake_post,
        )
        reply = provider.generate("Hello locally", "qwen2.5-1.5b-instruct")
        self.assertEqual(reply.text, "Offline local reply")
        self.assertEqual(captured["url"], "http://127.0.0.1:8080/v1/chat/completions")
        self.assertNotIn("Authorization", captured["headers"])

    def test_unconfigured_provider_raises_not_configured(self):
        provider = GroqProvider(api_key=None, models=("llama-3.3-70b-versatile",), timeout=10, max_tokens=256)
        self.assertFalse(provider.configured)
        with self.assertRaises(ProviderError) as ctx:
            provider.generate("Hi", "llama-3.3-70b-versatile")
        self.assertEqual(ctx.exception.kind, "not_configured")

    def test_malformed_response_raises_bad_response(self):
        provider = GroqProvider(
            api_key="k",
            models=("m1",),
            timeout=10,
            max_tokens=256,
            post=lambda u, h, p, t: {"choices": []},
        )
        with self.assertRaises(ProviderError) as ctx:
            provider.generate("Hi", "m1")
        self.assertEqual(ctx.exception.kind, "bad_response")


if __name__ == "__main__":
    unittest.main()


class RegistryMultiProviderTests(unittest.TestCase):
    def test_registry_activates_groq_and_local_llm_when_configured(self):
        from backend.app.services.ai.registry import build_registry

        env = {
            "GROQ_API_KEY": "gsk_test",
            "LAILU_LOCAL_LLM_URL": "http://127.0.0.1:8080/v1",
            "LAILU_LOCAL_LLM_MODELS": "qwen2.5-1.5b",
            "LAILU_PROVIDER_PRIORITY": "groq,gemini,local_llm",
        }
        reg = build_registry(env)
        ids = [p.id for p in reg.ordered()]
        self.assertEqual(ids[:3], ["groq", "gemini", "local_llm"])
        self.assertEqual(reg.get("groq").available_models, ("llama-3.3-70b-versatile",))
        self.assertEqual(reg.get("local_llm").available_models, ("qwen2.5-1.5b",))
