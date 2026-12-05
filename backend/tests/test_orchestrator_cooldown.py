import unittest

from backend.app.services.ai.base import ProviderError
from backend.app.services.ai.orchestrator import Orchestrator, AllProvidersFailed
from backend.app.services.ai.registry import build_registry

FM_KEY = "test-fm-key"
OR_KEY = "test-or-key"

FM_OK = {"content": [{"type": "text", "text": "FreeModel reply"}]}
OR_OK = {"choices": [{"message": {"content": "OpenRouter reply"}}]}


def make_transport(*outcomes):
    calls = []
    queue = list(outcomes)

    def post(url, headers, payload, timeout):
        calls.append(url)
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    post.calls = calls
    return post


def make_orchestrator(post, clock):
    env = {
        "FREEMODEL_API_KEY": FM_KEY,
        "OPENROUTER_API_KEY": OR_KEY,
        "LAILU_OPENROUTER_MODELS": "test/model",
    }
    return Orchestrator(
        build_registry(env, post=post),
        cooldown_seconds=60,
        clock=clock,
    )


class CooldownTests(unittest.TestCase):
    def test_rate_limited_provider_is_skipped_on_next_auto_request(self):
        now = [100.0]
        post = make_transport(
            ProviderError("rate_limit"),
            OR_OK,
            OR_OK,
        )
        orch = make_orchestrator(post, lambda: now[0])

        first = orch.chat("hello", mode="auto")
        second = orch.chat("hello again", mode="auto")

        self.assertEqual(first.provider, "openrouter")
        self.assertEqual(second.provider, "openrouter")
        self.assertEqual(len(post.calls), 3)

    def test_provider_is_retried_after_cooldown_expires(self):
        now = [100.0]
        post = make_transport(
            ProviderError("rate_limit"),
            OR_OK,
            FM_OK,
        )
        orch = make_orchestrator(post, lambda: now[0])

        first = orch.chat("hello", mode="auto")
        self.assertEqual(first.provider, "openrouter")

        now[0] += 61
        second = orch.chat("hello again", mode="auto")

        self.assertEqual(second.provider, "freemodel")
        self.assertEqual(len(post.calls), 3)

    def test_manual_mode_is_not_blocked_by_auto_cooldown(self):
        now = [100.0]
        post = make_transport(
            ProviderError("rate_limit"),
            OR_OK,
            FM_OK,
        )
        orch = make_orchestrator(post, lambda: now[0])

        orch.chat("hello", mode="auto")
        manual = orch.chat(
            "manual request",
            mode="manual",
            provider_id="freemodel",
            model="claude-haiku-5.5",
        )

        self.assertEqual(manual.provider, "freemodel")
        self.assertEqual(manual.mode, "manual")
        self.assertEqual(len(post.calls), 3)

    def test_all_cooled_providers_raise_all_failed(self):
        now = [100.0]
        post = make_transport(
            ProviderError("rate_limit"),
            ProviderError("rate_limit"),
        )
        orch = make_orchestrator(post, lambda: now[0])

        with self.assertRaises(AllProvidersFailed):
            orch.chat("hello", mode="auto")

        with self.assertRaises(AllProvidersFailed):
            orch.chat("hello again", mode="auto")

        self.assertEqual(len(post.calls), 2)


if __name__ == "__main__":
    unittest.main()
