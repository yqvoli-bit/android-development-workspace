"""Phase 2 tests. Standard library only. No network calls: all provider I/O is mocked."""
import json
import unittest
from unittest import mock

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app.routes import ai as ai_routes
from backend.app.routes import chat as chat_routes
from backend.app.schemas import ChatRequest, ChatResponse
from backend.app.services import chat_service
from backend.app.services.ai.base import ProviderError, post_json
from backend.app.services.ai.free_model import FreeModelProvider
from backend.app.services.ai.openrouter import OpenRouterProvider
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import build_registry

FM_KEY = "test-freemodel-secret-AAAA"
OR_KEY = "test-openrouter-secret-BBBB"

FM_OK = {"content": [{"type": "text", "text": "hello from freemodel"}]}
OR_OK = {"choices": [{"message": {"content": "hello from openrouter"}}]}


def scripted(*outcomes):
    """Fake transport. Each outcome is a body to return or a ProviderError to raise."""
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
        "FREEMODEL_API_KEY": FM_KEY,
        "OPENROUTER_API_KEY": OR_KEY,
        "LAILU_OPENROUTER_MODELS": "openai/gpt-x",
    }
    base.update(extra)
    return base


class RegistryTests(unittest.TestCase):
    def test_default_order_and_models(self):
        reg = build_registry(env(), post=scripted())
        self.assertEqual([p.id for p in reg.ordered()], ["freemodel", "gemini", "openrouter"])
        fm = reg.get("freemodel")
        self.assertEqual(fm.available_models, ("claude-haiku-5.5",))

    def test_priority_env_reorders_and_ignores_unknown(self):
        reg = build_registry(env(LAILU_PROVIDER_PRIORITY="openrouter,nope,freemodel"), post=scripted())
        self.assertEqual([p.id for p in reg.ordered()], ["openrouter", "freemodel", "gemini"])

    def test_missing_provider_in_priority_is_appended(self):
        reg = build_registry(env(LAILU_PROVIDER_PRIORITY="openrouter"), post=scripted())
        self.assertEqual([p.id for p in reg.ordered()], ["openrouter", "freemodel", "gemini"])

    def test_no_default_openrouter_model(self):
        reg = build_registry({"OPENROUTER_API_KEY": OR_KEY}, post=scripted())
        self.assertEqual(reg.get("openrouter").available_models, ())

    def test_model_list_is_configurable(self):
        reg = build_registry(env(LAILU_FREEMODEL_MODELS="a, b ,a"), post=scripted())
        self.assertEqual(reg.get("freemodel").available_models, ("a", "b"))

    def test_bad_numeric_settings_fall_back_to_defaults(self):
        reg = build_registry(env(LAILU_AI_TIMEOUT_SECONDS="abc"), post=scripted())
        self.assertEqual(reg.get("freemodel").timeout, 30.0)


class MissingKeyTests(unittest.TestCase):
    def test_missing_key_reports_not_configured(self):
        reg = build_registry({}, post=scripted())
        status = {p["id"]: p for p in (x.status() for x in reg.ordered())}
        self.assertFalse(status["freemodel"]["configured"])
        self.assertFalse(status["freemodel"]["available"])
        self.assertEqual(status["freemodel"]["models"], [])
        self.assertIn("FREEMODEL_API_KEY", status["freemodel"]["reason"])

    def test_blank_key_counts_as_missing(self):
        reg = build_registry(env(FREEMODEL_API_KEY="   "), post=scripted())
        self.assertFalse(reg.get("freemodel").configured)

    def test_generate_without_key_makes_no_request(self):
        post = scripted()
        reg = build_registry({}, post=post)
        with self.assertRaises(ProviderError) as ctx:
            reg.get("freemodel").generate("hi", "claude-haiku-5.5")
        self.assertEqual(ctx.exception.kind, "not_configured")
        self.assertEqual(post.calls, [])

    def test_status_never_contains_key_material(self):
        reg = build_registry(env(), post=scripted())
        blob = json.dumps([p.status() for p in reg.ordered()])
        self.assertNotIn(FM_KEY, blob)
        self.assertNotIn(OR_KEY, blob)


class ManualSelectionTests(unittest.TestCase):
    def test_manual_uses_named_provider_and_model(self):
        post = scripted(OR_OK)
        orch = Orchestrator(build_registry(env(), post=post))
        out = orch.chat("hi", mode="manual", provider_id="openrouter", model="openai/gpt-x")
        self.assertEqual((out.provider, out.model, out.mode), ("openrouter", "openai/gpt-x", "manual"))
        self.assertEqual(out.reply, "hello from openrouter")
        self.assertEqual(len(post.calls), 1)

    def test_manual_rejects_unknown_model(self):
        orch = Orchestrator(build_registry(env(), post=scripted()))
        with self.assertRaises(Exception) as ctx:
            orch.chat("hi", mode="manual", provider_id="freemodel", model="not-a-model")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_manual_unconfigured_provider_is_503(self):
        orch = Orchestrator(build_registry({}, post=scripted()))
        with self.assertRaises(Exception) as ctx:
            orch.chat("hi", mode="manual", provider_id="freemodel", model="claude-haiku-5.5")
        self.assertEqual(ctx.exception.status_code, 503)

    def test_manual_does_not_fall_back_on_transient_error(self):
        post = scripted(ProviderError("timeout"))
        orch = Orchestrator(build_registry(env(), post=post))
        with self.assertRaises(ProviderError) as ctx:
            orch.chat("hi", mode="manual", provider_id="freemodel", model="claude-haiku-5.5")
        self.assertEqual(ctx.exception.kind, "timeout")
        self.assertEqual(len(post.calls), 1)


class AutomaticSelectionTests(unittest.TestCase):
    def test_auto_uses_first_priority_provider(self):
        post = scripted(FM_OK)
        orch = Orchestrator(build_registry(env(), post=post))
        out = orch.chat("hi", mode="auto")
        self.assertEqual((out.provider, out.model, out.mode), ("freemodel", "claude-haiku-5.5", "auto"))
        self.assertEqual(out.reply, "hello from freemodel")

    def test_auto_skips_unconfigured_providers(self):
        post = scripted(OR_OK)
        orch = Orchestrator(build_registry({"OPENROUTER_API_KEY": OR_KEY, "LAILU_OPENROUTER_MODELS": "m1"}, post=post))
        out = orch.chat("hi", mode="auto")
        self.assertEqual(out.provider, "openrouter")
        self.assertEqual(out.model, "m1")

    def test_auto_falls_back_on_transient_failure(self):
        for kind in ("timeout", "network", "rate_limit", "server"):
            with self.subTest(kind=kind):
                post = scripted(ProviderError(kind), OR_OK)
                orch = Orchestrator(build_registry(env(), post=post))
                out = orch.chat("hi", mode="auto")
                self.assertEqual(out.provider, "openrouter")
                self.assertEqual(len(post.calls), 2)

    def test_auto_does_not_fall_back_on_auth_error(self):
        post = scripted(ProviderError("auth"), OR_OK)
        orch = Orchestrator(build_registry(env(), post=post))
        with self.assertRaises(ProviderError) as ctx:
            orch.chat("hi", mode="auto")
        self.assertEqual(ctx.exception.kind, "auth")
        self.assertEqual(len(post.calls), 1)

    def test_auto_does_not_fall_back_on_invalid_request(self):
        post = scripted(ProviderError("invalid_request"), OR_OK)
        orch = Orchestrator(build_registry(env(), post=post))
        with self.assertRaises(ProviderError) as ctx:
            orch.chat("hi", mode="auto")
        self.assertEqual(ctx.exception.kind, "invalid_request")
        self.assertEqual(len(post.calls), 1)

    def test_auto_all_transient_failures_raise_all_failed(self):
        post = scripted(ProviderError("timeout"), ProviderError("server"))
        orch = Orchestrator(build_registry(env(), post=post))
        from backend.app.services.ai.orchestrator import AllProvidersFailed
        with self.assertRaises(AllProvidersFailed) as ctx:
            orch.chat("hi", mode="auto")
        self.assertEqual(ctx.exception.attempted, ["freemodel", "openrouter"])

    def test_auto_with_nothing_configured_raises_no_provider(self):
        from backend.app.services.ai.orchestrator import NoProviderAvailable
        orch = Orchestrator(build_registry({}, post=scripted()))
        with self.assertRaises(NoProviderAvailable):
            orch.chat("hi", mode="auto")

    def test_unknown_mode_rejected(self):
        orch = Orchestrator(build_registry(env(), post=scripted()))
        with self.assertRaises(Exception) as ctx:
            orch.chat("hi", mode="weird")
        self.assertEqual(ctx.exception.status_code, 400)



class IntelligentRoutingTests(unittest.TestCase):

    def test_higher_capability_score_beats_provider_priority(self):
        post = scripted(OR_OK)
        profiles = {
            ("freemodel", "claude-haiku-5.5"): {"medical": 0.5},
            ("openrouter", "openai/gpt-x"): {"medical": 0.9},
        }
        orch = Orchestrator(
            build_registry(env(), post=post),
            capability_profiles=profiles,
        )

        out = orch.chat(
            "Explain the differential diagnosis of this disease",
            mode="auto",
        )

        self.assertEqual(out.provider, "openrouter")
        self.assertEqual(out.model, "openai/gpt-x")
        self.assertEqual(out.task_category, "medical")
        self.assertEqual(out.capability_score, 0.9)
        self.assertIn("0.90", out.selection_reason)

    def test_equal_scores_respect_provider_priority(self):
        post = scripted(FM_OK)
        profiles = {
            ("freemodel", "claude-haiku-5.5"): {"medical": 0.8},
            ("openrouter", "openai/gpt-x"): {"medical": 0.8},
        }
        orch = Orchestrator(
            build_registry(env(), post=post),
            capability_profiles=profiles,
        )

        out = orch.chat(
            "Explain the differential diagnosis of this disease",
            mode="auto",
        )

        self.assertEqual(out.provider, "freemodel")
        self.assertEqual(out.capability_score, 0.8)

    def test_scored_model_beats_unknown_capability(self):
        post = scripted(OR_OK)
        profiles = {
            ("openrouter", "openai/gpt-x"): {"medical": 0.4},
        }
        orch = Orchestrator(
            build_registry(env(), post=post),
            capability_profiles=profiles,
        )

        out = orch.chat(
            "Explain the differential diagnosis of this disease",
            mode="auto",
        )

        self.assertEqual(out.provider, "openrouter")
        self.assertEqual(out.capability_score, 0.4)

    def test_best_model_within_same_provider_is_selected(self):
        post = scripted(FM_OK)
        configured = env(LAILU_FREEMODEL_MODELS="model-a,model-b")
        profiles = {
            ("freemodel", "model-a"): {"medical": 0.3},
            ("freemodel", "model-b"): {"medical": 0.9},
        }
        orch = Orchestrator(
            build_registry(configured, post=post),
            capability_profiles=profiles,
        )

        out = orch.chat(
            "Explain the differential diagnosis of this disease",
            mode="auto",
        )

        self.assertEqual(out.provider, "freemodel")
        self.assertEqual(out.model, "model-b")
        self.assertEqual(out.capability_score, 0.9)

    def test_transient_failure_tries_next_model_same_provider(self):
        post = scripted(ProviderError("timeout"), FM_OK)
        configured = env(LAILU_FREEMODEL_MODELS="model-a,model-b")
        profiles = {
            ("freemodel", "model-a"): {"medical": 0.9},
            ("freemodel", "model-b"): {"medical": 0.8},
        }
        orch = Orchestrator(
            build_registry(configured, post=post),
            capability_profiles=profiles,
        )

        out = orch.chat(
            "Explain the differential diagnosis of this disease",
            mode="auto",
        )

        self.assertEqual(out.model, "model-b")
        self.assertEqual(out.provider, "freemodel")
        self.assertEqual(len(post.calls), 2)


class ProviderFailureTests(unittest.TestCase):
    def test_http_status_mapping(self):
        cases = {401: "auth", 403: "auth", 429: "rate_limit", 500: "server", 503: "server", 400: "invalid_request"}
        import urllib.error
        for code, kind in cases.items():
            with self.subTest(code=code):
                err = urllib.error.HTTPError("https://x", code, "msg", {}, None)
                with mock.patch("urllib.request.urlopen", side_effect=err):
                    with self.assertRaises(ProviderError) as ctx:
                        post_json("https://x", {}, {}, 1)
                self.assertEqual(ctx.exception.kind, kind)

    def test_timeout_and_network_errors(self):
        import socket
        import urllib.error
        with mock.patch("urllib.request.urlopen", side_effect=socket.timeout()):
            with self.assertRaises(ProviderError) as ctx:
                post_json("https://x", {}, {}, 1)
        self.assertEqual(ctx.exception.kind, "timeout")
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError(socket.timeout())):
            with self.assertRaises(ProviderError) as ctx:
                post_json("https://x", {}, {}, 1)
        self.assertEqual(ctx.exception.kind, "timeout")
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("dns")):
            with self.assertRaises(ProviderError) as ctx:
                post_json("https://x", {}, {}, 1)
        self.assertEqual(ctx.exception.kind, "network")

    def test_bad_json_is_bad_response(self):
        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return b"<html>not json"
        with mock.patch("urllib.request.urlopen", return_value=FakeResp()):
            with self.assertRaises(ProviderError) as ctx:
                post_json("https://x", {}, {}, 1)
        self.assertEqual(ctx.exception.kind, "bad_response")

    def test_freemodel_parses_and_rejects_malformed(self):
        p = FreeModelProvider(api_key="k", models=["m"], timeout=1, max_tokens=10, post=scripted())
        self.assertEqual(p.parse_response(FM_OK), "hello from freemodel")
        for bad in ({}, {"content": []}, {"content": [{"type": "text", "text": "  "}]}, "x"):
            with self.subTest(bad=bad), self.assertRaises(ProviderError):
                p.parse_response(bad)

    def test_openrouter_parses_and_rejects_malformed(self):
        p = OpenRouterProvider(api_key="k", models=["m"], timeout=1, max_tokens=10, post=scripted())
        self.assertEqual(p.parse_response(OR_OK), "hello from openrouter")
        for bad in ({}, {"choices": []}, {"choices": [{"message": {"content": None}}]}):
            with self.subTest(bad=bad), self.assertRaises(ProviderError):
                p.parse_response(bad)

    def test_request_shapes_and_timeout(self):
        post = scripted(FM_OK, OR_OK)
        reg = build_registry(env(LAILU_AI_TIMEOUT_SECONDS="7"), post=post)
        reg.get("freemodel").generate("hi", "claude-haiku-5.5")
        reg.get("openrouter").generate("hi", "openai/gpt-x")
        fm_call, or_call = post.calls
        self.assertEqual(fm_call["url"], "https://freemodel.in/v1/messages")
        self.assertEqual(fm_call["headers"]["x-api-key"], FM_KEY)
        self.assertEqual(fm_call["payload"]["model"], "claude-haiku-5.5")
        self.assertEqual(fm_call["timeout"], 7.0)
        self.assertEqual(or_call["url"], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(or_call["headers"]["Authorization"], f"Bearer {OR_KEY}")
        self.assertEqual(or_call["payload"]["messages"], [{"role": "user", "content": "hi"}])


class SecretExposureTests(unittest.TestCase):
    def test_provider_error_text_never_contains_key_or_upstream_body(self):
        import urllib.error
        body = FM_KEY + " upstream detail"
        err = urllib.error.HTTPError("https://freemodel.in", 401, "Unauthorized", {}, None)
        err.read = lambda *a: body.encode()
        with mock.patch("urllib.request.urlopen", side_effect=err):
            reg = build_registry(env(), post=post_json)
            with self.assertRaises(ProviderError) as ctx:
                reg.get("freemodel").generate("hi", "claude-haiku-5.5")
        self.assertNotIn(FM_KEY, str(ctx.exception))
        self.assertNotIn("upstream detail", str(ctx.exception))

    def test_route_error_detail_has_no_secret(self):
        orch = Orchestrator(build_registry(env(), post=scripted(ProviderError("auth"))))
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            with self.assertRaises(HTTPException) as ctx:
                chat_routes.chat(ChatRequest(message="hi", mode="auto"))
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertNotIn(FM_KEY, str(ctx.exception.detail))
        self.assertNotIn(OR_KEY, str(ctx.exception.detail))

    def test_provider_discovery_response_has_no_secret(self):
        reg = build_registry(env(), post=scripted())
        with mock.patch("backend.app.routes.ai.get_orchestrator", return_value=Orchestrator(reg)):
            blob = ai_routes.providers().model_dump_json() + ai_routes.models().model_dump_json()
        self.assertNotIn(FM_KEY, blob)
        self.assertNotIn(OR_KEY, blob)


class ChatApiValidationTests(unittest.TestCase):
    def test_message_required_and_bounded(self):
        for bad in ({}, {"message": ""}, {"message": "x" * 4001}):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                ChatRequest(**bad)

    def test_legacy_request_still_valid(self):
        req = ChatRequest(message="hello")
        self.assertEqual(req.mode, "auto")
        self.assertIsNone(req.provider)

    def test_mode_must_be_auto_or_manual(self):
        with self.assertRaises(ValidationError):
            ChatRequest(message="hi", mode="sometimes")

    def test_collab_mode_defaults_and_is_bounded(self):
        self.assertEqual(ChatRequest(message="hi").collab_mode, "normal")
        req = ChatRequest(message="hi", collab_mode="deep_research")
        self.assertEqual(req.collab_mode, "deep_research")
        with self.assertRaises(ValidationError):
            ChatRequest(message="hi", collab_mode="turbo")

    def test_collab_mode_is_passed_to_reply(self):
        response = ChatResponse(
            reply="ok", provider="freemodel", model="claude-haiku-5.5", is_demo=False, mode="auto"
        )
        with mock.patch.object(chat_routes, "get_reply", return_value=response) as spy:
            out = chat_routes.chat(ChatRequest(message="hi", collab_mode="coding_review"))
        self.assertEqual(spy.call_args.kwargs["collab_mode"], "coding_review")
        self.assertEqual(out.reply, "ok")

    def test_provider_id_pattern_rejects_injection(self):
        for bad in ("../etc", "free model", "x;rm", "FREEMODEL!"):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                ChatRequest(message="hi", provider=bad)

    def test_manual_without_provider_or_model_is_422(self):
        with self.assertRaises(HTTPException) as ctx:
            chat_routes.chat(ChatRequest(message="hi", mode="manual", provider="freemodel"))
        self.assertEqual(ctx.exception.status_code, 422)

    def test_offline_reply_when_nothing_configured(self):
        orch = Orchestrator(build_registry({}, post=scripted()))
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Hello Lailu"))
        self.assertFalse(out.is_demo)
        self.assertTrue(out.is_offline)
        self.assertEqual(out.provider, "local")
        self.assertEqual(out.model, "offline-v1")

    def test_real_reply_shape(self):
        orch = Orchestrator(build_registry(env(), post=scripted(FM_OK)))
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="hi"))
        self.assertFalse(out.is_demo)
        self.assertEqual((out.provider, out.model, out.mode), ("freemodel", "claude-haiku-5.5", "auto"))

    def test_provider_outage_falls_back_to_offline_in_auto_mode(self):
        orch = Orchestrator(build_registry(env(), post=scripted(ProviderError("timeout"), ProviderError("network"))))
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="hi"))
        self.assertTrue(out.is_offline)
        self.assertFalse(out.is_demo)
        self.assertEqual(out.provider, "local")
        self.assertEqual(out.model, "offline-v1")


class ProviderListingTests(unittest.TestCase):
    def test_listing_marks_unconfigured_and_lists_models(self):
        reg = build_registry({"FREEMODEL_API_KEY": FM_KEY}, post=scripted())
        with mock.patch("backend.app.routes.ai.get_orchestrator", return_value=Orchestrator(reg)):
            data = ai_routes.providers()
            models = ai_routes.models()
        by_id = {p.id: p for p in data.providers}
        self.assertTrue(by_id["freemodel"].available)
        self.assertFalse(by_id["openrouter"].available)
        self.assertEqual(data.priority, ["freemodel", "gemini", "openrouter"])
        self.assertEqual([(m.provider, m.model) for m in models.models], [("freemodel", "claude-haiku-5.5")])


if __name__ == "__main__":
    unittest.main()
