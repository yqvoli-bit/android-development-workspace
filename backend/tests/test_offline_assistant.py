"""Regression tests for Offline Assistant v1 using isolated SQLite storage."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.app.routes import chat as chat_routes
from backend.app.schemas import ChatRequest
from backend.app.services import chat_service
from backend.app.services.ai.base import ProviderError
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import build_registry
from backend.app.services.memory import database
from backend.app.services.memory.conversations import (
    add_message,
    create_conversation,
    get_conversation,
)
from backend.app.services.memory.store import add_memory


def scripted(*outcomes):
    queue = list(outcomes)

    def post(url, headers, payload, timeout):
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return post


def env(**extra):
    base = {
        "FREEMODEL_API_KEY": "test-fm-key",
        "OPENROUTER_API_KEY": "test-or-key",
        "LAILU_OPENROUTER_MODELS": "openai/gpt-x",
    }
    base.update(extra)
    return base


class OfflineAssistantTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._db_patch = mock.patch.object(
            database, "DATABASE_PATH", Path(self._tmp.name) / "test_lailu.db"
        )
        self._db_patch.start()
        database.init_database()

    def tearDown(self):
        self._db_patch.stop()
        self._tmp.cleanup()

    def _unconfigured_orch(self):
        return Orchestrator(build_registry({}, post=scripted()))

    def test_approved_memory_search_returns_matches(self):
        add_memory(
            category="personal",
            content="My cat is named Lailu and loves tuna.",
            source="manual",
            is_confirmed=True,
        )
        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="What do you remember about Lailu?"))

        self.assertTrue(out.is_offline)
        self.assertIn("Lailu", out.reply)
        self.assertIn("[personal]", out.reply)

    def test_unapproved_memories_never_appear_offline(self):
        add_memory(
            category="personal",
            content="Secret unapproved vault code 9944.",
            source="chat_suggestion",
            is_confirmed=False,
        )
        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="What do you remember about vault code?"))

        self.assertTrue(out.is_offline)
        self.assertNotIn("9944", out.reply)
        self.assertIn("Unapproved suggestions are excluded", out.reply)

    def test_no_matching_memory_message(self):
        add_memory(
            category="goal",
            content="Complete MBBS final revision.",
            source="manual",
            is_confirmed=True,
        )
        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Show my memories about quantum rockets"))

        self.assertTrue(out.is_offline)
        self.assertIn("couldn't find a relevant approved saved memory", out.reply)

    def test_recent_conversation_listing(self):
        c1 = create_conversation(title="Cardiology Notes")
        add_message(c1["id"], "user", "Review mitral stenosis")
        c2 = create_conversation(title="Termux Setup")
        add_message(c2["id"], "user", "Check Python venv")

        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Show my recent conversations"))

        self.assertTrue(out.is_offline)
        self.assertIn("Review mitral stenosis", out.reply)
        self.assertIn("Check Python venv", out.reply)

    def test_conversation_keyword_search(self):
        c1 = create_conversation(title="Pharmacology Session")
        add_message(c1["id"], "user", "Explain beta blockers and propranolol")
        c2 = create_conversation(title="Weekend Plans")
        add_message(c2["id"], "user", "Buy groceries")

        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Find a conversation about propranolol"))

        self.assertTrue(out.is_offline)
        self.assertIn("Explain beta blockers and propranolol", out.reply)
        self.assertNotIn("Buy groceries", out.reply)

    def test_unsupported_offline_request_explains_limits(self):
        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Write a Python binary search function"))

        self.assertTrue(out.is_offline)
        self.assertIn("offline mode", out.reply.casefold())
        self.assertIn("No cloud AI response was generated", out.reply)

    def test_provider_outage_fallback_in_auto_mode(self):
        orch = Orchestrator(
            build_registry(
                env(),
                post=scripted(ProviderError("rate_limit"), ProviderError("timeout")),
            )
        )
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Explain nephrotic syndrome"))

        self.assertTrue(out.is_offline)
        self.assertFalse(out.is_demo)
        self.assertEqual(out.provider, "local")
        self.assertEqual(out.model, "offline-v1")

    def test_manual_mode_does_not_silently_fall_back_to_offline(self):
        orch = Orchestrator(
            build_registry(env(), post=scripted(ProviderError("rate_limit")))
        )
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            with self.assertRaises(HTTPException) as ctx:
                chat_routes.chat(
                    ChatRequest(
                        message="Hello",
                        mode="manual",
                        provider="freemodel",
                        model="claude-haiku-5.5",
                    )
                )
        self.assertEqual(ctx.exception.status_code, 503)

    def test_is_offline_metadata_false_when_cloud_succeeds(self):
        orch = Orchestrator(
            build_registry(
                env(),
                post=scripted({"content": [{"type": "text", "text": "Cloud OK"}]}),
            )
        )
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="Hello"))

        self.assertFalse(out.is_offline)
        self.assertFalse(out.is_demo)
        self.assertEqual(out.provider, "freemodel")

    def test_persistence_of_offline_responses(self):
        orch = self._unconfigured_orch()
        with mock.patch.object(chat_service, "get_orchestrator", return_value=orch):
            out = chat_routes.chat(ChatRequest(message="List my conversations"))

        saved = get_conversation(out.conversation_id)
        self.assertIsNotNone(saved)
        self.assertEqual(len(saved["messages"]), 2)
        assistant_msg = saved["messages"][1]
        self.assertEqual(assistant_msg["role"], "assistant")
        self.assertEqual(assistant_msg["provider"], "local")
        self.assertEqual(assistant_msg["model"], "offline-v1")
        self.assertEqual(assistant_msg["content"], out.reply)


if __name__ == "__main__":
    unittest.main()
