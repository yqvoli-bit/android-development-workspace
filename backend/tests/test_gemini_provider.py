"""Tests for Google Gemini provider integration (mocked network I/O only)."""
import json
import unittest
import urllib.error
from unittest import mock

from backend.app.routes import ai as ai_routes
from backend.app.services.ai.base import ProviderError, post_json
from backend.app.services.ai.gemini import GeminiProvider
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import build_registry

GEM_KEY = "test-gemini-secret-CCCC"
GEM_OK = {
    "candidates": [
        {
            "content": {
                "role": "model",
                "parts": [{"text": "Hello from Gemini"}],
            }
        }
    ]
}


def scripted(*outcomes):
    calls = []
    queue = list(outcomes)

    def post(url, headers, payload, timeout):
        calls.append({"url": url, "headers": dict(headers), "payload": payload, "timeout": timeout})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    post.calls = calls
    return post


def env(**extra):
    base = {
        "GEMINI_API_KEY": GEM_KEY,
        "LAILU_GEMINI_MODELS": "gemini-2.5-flash",
    }
    base.update(extra)
    return base


class GeminiProviderTests(unittest.TestCase):
    def test_no_default_model_without_configuration(self):
        reg = build_registry({"GEMINI_API_KEY": GEM_KEY}, post=scripted())
        gem = reg.get("gemini")
        self.assertIsNotNone(gem)
        self.assertTrue(gem.configured)
        self.assertEqual(gem.available_models, ())
        self.assertFalse(gem.status()["available"])

    def test_request_shape_headers_and_system_instruction(self):
        post = scripted(GEM_OK)
        reg = build_registry(env(LAILU_AI_TIMEOUT_SECONDS="12", LAILU_AI_MAX_TOKENS="512"), post=post)
        reply = reg.get("gemini").generate(
            "Explain nephron function",
            "gemini-2.5-flash",
            system_context="Use concise medical bullets.",
        )
        self.assertEqual(reply.text, "Hello from Gemini")
        self.assertEqual(reply.provider, "gemini")
        self.assertEqual(reply.model, "gemini-2.5-flash")

        self.assertEqual(len(post.calls), 1)
        call = post.calls[0]
        self.assertEqual(
            call["url"],
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
        )
        self.assertNotIn(GEM_KEY, call["url"])
        self.assertEqual(call["headers"]["x-goog-api-key"], GEM_KEY)
        self.assertEqual(call["timeout"], 12.0)
        self.assertEqual(
            call["payload"],
            {
                "contents": [{"role": "user", "parts": [{"text": "Explain nephron function"}]}],
                "generationConfig": {"maxOutputTokens": 512},
                "systemInstruction": {"parts": [{"text": "Use concise medical bullets."}]},
            },
        )

    def test_parses_multi_part_text_and_rejects_malformed_bodies(self):
        provider = GeminiProvider(api_key="k", models=["m"], timeout=5, max_tokens=100, post=scripted())
        multi = {
            "candidates": [
                {"content": {"parts": [{"text": "Part one. "}, {"text": "Part two."}]}}
            ]
        }
        self.assertEqual(provider.parse_response(multi), "Part one. Part two.")

        for bad in (
            {},
            {"candidates": []},
            {"candidates": [{}]},
            {"candidates": [{"finishReason": "SAFETY"}]},
            {"candidates": [{"content": {"parts": []}}]},
            {"candidates": [{"content": {"parts": [{"text": "   "}]}}]},
            "not-a-dict",
        ):
            with self.subTest(bad=bad), self.assertRaises(ProviderError) as ctx:
                provider.parse_response(bad)
            self.assertEqual(ctx.exception.kind, "bad_response")

    def test_http_error_mapping_and_secret_redaction(self):
        for code, expected_kind in ((401, "auth"), (403, "auth"), (429, "rate_limit"), (503, "server")):
            with self.subTest(code=code):
                err = urllib.error.HTTPError(
                    "https://generativelanguage.googleapis.com",
                    code,
                    "Error",
                    {},
                    None,
                )
                err.read = lambda *a: (GEM_KEY + " secret upstream text").encode()
                with mock.patch("urllib.request.urlopen", side_effect=err):
                    reg = build_registry(env(), post=post_json)
                    with self.assertRaises(ProviderError) as ctx:
                        reg.get("gemini").generate("hi", "gemini-2.5-flash")
                self.assertEqual(ctx.exception.kind, expected_kind)
                self.assertNotIn(GEM_KEY, str(ctx.exception))
                self.assertNotIn("secret upstream text", str(ctx.exception))

    def test_discovery_endpoints_never_expose_gemini_key(self):
        reg = build_registry(env(), post=scripted())
        with mock.patch("backend.app.routes.ai.get_orchestrator", return_value=Orchestrator(reg)):
            blob = ai_routes.providers().model_dump_json() + ai_routes.models().model_dump_json()
        self.assertNotIn(GEM_KEY, blob)
        self.assertIn("gemini-2.5-flash", blob)

    def test_auto_fallback_from_rate_limited_freemodel_to_gemini(self):
        post = scripted(ProviderError("rate_limit"), GEM_OK)
        reg = build_registry(
            {
                "FREEMODEL_API_KEY": "fm-key",
                "GEMINI_API_KEY": GEM_KEY,
                "LAILU_GEMINI_MODELS": "gemini-2.5-flash",
            },
            post=post,
        )
        orch = Orchestrator(reg)
        out = orch.chat("Summarize renal physiology", mode="auto")
        self.assertEqual(out.provider, "gemini")
        self.assertEqual(out.model, "gemini-2.5-flash")
        self.assertEqual(out.reply, "Hello from Gemini")
        self.assertEqual(len(post.calls), 2)

    def test_capability_score_routes_directly_to_gemini(self):
        post = scripted(GEM_OK)
        reg = build_registry(
            {
                "FREEMODEL_API_KEY": "fm-key",
                "GEMINI_API_KEY": GEM_KEY,
                "LAILU_GEMINI_MODELS": "gemini-2.5-flash",
            },
            post=post,
        )
        profiles = {
            ("freemodel", "claude-haiku-5.5"): {"medical": 0.6},
            ("gemini", "gemini-2.5-flash"): {"medical": 0.92},
        }
        orch = Orchestrator(reg, capability_profiles=profiles)
        out = orch.chat("Explain the differential diagnosis and treatment of this disease", mode="auto")
        self.assertEqual(out.provider, "gemini")
        self.assertEqual(out.model, "gemini-2.5-flash")
        self.assertEqual(out.capability_score, 0.92)
        self.assertEqual(len(post.calls), 1)


if __name__ == "__main__":
    unittest.main()
