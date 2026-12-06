"""Chat replies must say when memory or document lookup failed."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.routes import chat as chat_routes
from backend.app.schemas import ChatRequest
from backend.app.services import chat_service
from backend.app.services.ai.orchestrator import Orchestrator
from backend.app.services.ai.registry import build_registry
from backend.app.services.memory import database


def _offline_orchestrator():
    return Orchestrator(build_registry({}, post=lambda *args, **kwargs: {}))


class ChatNoticeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._db_patch = mock.patch.object(
            database, "DATABASE_PATH", Path(self._tmp.name) / "test_lailu.db"
        )
        self._db_patch.start()
        database.init_database()
        self._orchestrator_patch = mock.patch.object(
            chat_service, "get_orchestrator", return_value=_offline_orchestrator()
        )
        self._orchestrator_patch.start()

    def tearDown(self):
        self._orchestrator_patch.stop()
        self._db_patch.stop()
        self._tmp.cleanup()

    def test_memory_failure_is_reported(self):
        with mock.patch.object(
            chat_routes,
            "retrieve_relevant_memories",
            side_effect=RuntimeError("db locked"),
        ):
            out = chat_routes.chat(ChatRequest(message="Hello there"))

        self.assertTrue(any("Memory lookup failed" in n for n in out.notices))
        self.assertTrue(out.is_offline)

    def test_document_failure_is_reported(self):
        with mock.patch.object(
            chat_routes,
            "search_document_chunks",
            side_effect=RuntimeError("index unreadable"),
        ):
            out = chat_routes.chat(ChatRequest(message="Hello there"))

        self.assertTrue(any("Document search failed" in n for n in out.notices))

    def test_healthy_retrieval_has_no_notices(self):
        out = chat_routes.chat(ChatRequest(message="Hello there"))
        self.assertEqual(out.notices, [])


if __name__ == "__main__":
    unittest.main()
