"""Tests for Phase 7 document upload endpoints and grounded chat citations."""
import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException, UploadFile

from backend.app.routes import chat as chat_routes
from backend.app.routes import documents as doc_routes
from backend.app.schemas import ChatRequest, ChatResponse
from backend.app.services.memory import database


class DocumentApiAndCitationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = mock.patch.object(database, "DATABASE_PATH", Path(self.tmp.name) / "api_test.db")
        self.db_patch.start()
        database.init_database()

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def _upload(self, filename: str, content: bytes) -> dict:
        upload = UploadFile(filename=filename, file=io.BytesIO(content))
        return asyncio.run(doc_routes.upload_document(upload))

    def test_upload_list_inspect_and_delete_endpoints(self):
        created = self._upload(
            "obg_protocol.md",
            b"# Placental Abruption\nImmediate hemodynamic stabilization and fetal monitoring are essential.\n",
        )
        doc = created["document"]
        self.assertEqual(doc["filename"], "obg_protocol.md")

        listed = doc_routes.get_all_documents()
        self.assertEqual(len(listed["documents"]), 1)

        detail = doc_routes.get_single_document(doc["id"])
        self.assertEqual(detail["document"]["id"], doc["id"])
        self.assertEqual(len(detail["chunks"]), 1)

        deleted = doc_routes.remove_document(doc["id"])
        self.assertTrue(deleted["deleted"])

        with self.assertRaises(HTTPException) as ctx:
            doc_routes.get_single_document(doc["id"])
        self.assertEqual(ctx.exception.status_code, 404)

    def test_upload_rejects_invalid_extension_with_415(self):
        with self.assertRaises(HTTPException) as ctx:
            self._upload("program.exe", b"exedata")
        self.assertEqual(ctx.exception.status_code, 415)

    def test_chat_attaches_verified_sources_and_passes_context(self):
        created = self._upload(
            "siadh_notes.md",
            b"# SIADH Diagnosis\nWater loading test shows impaired free water excretion.\n",
        )
        doc_id = created["document"]["id"]
        captured_context = {}

        def fake_get_reply(message, *, mode, provider, model, system_context=None, images=None, collab_mode="normal"):
            captured_context["value"] = system_context
            captured_context["message"] = message
            return ChatResponse(
                reply="SIADH impairs free water excretion [siadh_notes.md · SIADH Diagnosis].",
                provider="gemini",
                model="gemini-3.5-flash-lite",
                is_demo=False,
                mode=mode,
            )

        with mock.patch("backend.app.routes.chat.get_reply", side_effect=fake_get_reply):
            res = chat_routes.chat(
                ChatRequest(message="What does the water loading test show in SIADH?", document_ids=[doc_id])
            )

        self.assertIn("<reference_data>", captured_context["message"])
        self.assertIn("siadh_notes.md · SIADH Diagnosis", captured_context["message"])
        self.assertNotIn("siadh_notes.md · SIADH Diagnosis", captured_context["value"])
        self.assertIn("untrusted reference data", captured_context["value"])
        self.assertEqual(len(res.sources_used), 1)
        self.assertEqual(res.sources_used[0]["document_id"], doc_id)
        self.assertEqual(res.sources_used[0]["citation"], "siadh_notes.md · SIADH Diagnosis")


if __name__ == "__main__":
    unittest.main()
