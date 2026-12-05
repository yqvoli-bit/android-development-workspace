"""Tests for Phase 8 Academy study material generation and persistence."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.app.routes import academy as academy_routes
from backend.app.schemas import ChatResponse
from backend.app.services.documents.store import ingest_document
from backend.app.services.memory import database


class AcademyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = mock.patch.object(database, "DATABASE_PATH", Path(self.tmp.name) / "academy.db")
        self.db_patch.start()
        database.init_database()

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_requires_uploaded_document(self):
        with self.assertRaises(HTTPException) as ctx:
            academy_routes.create_study_material(
                academy_routes.AcademyGenerateRequest(kind="summary")
            )
        self.assertEqual(ctx.exception.status_code, 400)

    def test_generate_flashcards_and_persist(self):
        doc = ingest_document(
            "endocrine.md",
            b"# SIADH\nSIADH causes euvolemic hyponatremia with concentrated urine.\n",
        )
        cards = [
            {
                "front": "What type of hyponatremia does SIADH cause?",
                "back": "Euvolemic hyponatremia with concentrated urine.",
                "source": "endocrine.md · SIADH",
            }
        ]
        fake_reply = ChatResponse(
            reply=json.dumps(cards),
            provider="gemini",
            model="gemini-3.5-flash-lite",
            is_demo=False,
            mode="auto",
        )

        with mock.patch("backend.app.services.academy.generator.get_reply", return_value=fake_reply):
            res = academy_routes.create_study_material(
                academy_routes.AcademyGenerateRequest(
                    kind="flashcards",
                    document_ids=[doc["id"]],
                    count=1,
                )
            )

        item = res["item"]
        self.assertEqual(item["kind"], "flashcards")
        self.assertEqual(len(item["content"]["items"]), 1)
        self.assertEqual(item["content"]["items"][0]["front"], cards[0]["front"])

        listed = academy_routes.get_all_study_items(kind="flashcards")
        self.assertEqual(len(listed["items"]), 1)

        deleted = academy_routes.remove_study_item(item["id"])
        self.assertTrue(deleted["deleted"])
        self.assertEqual(academy_routes.get_all_study_items()["items"], [])

    def test_generate_mcq_strips_markdown_code_fences(self):
        doc = ingest_document(
            "cardio.md",
            b"# Mitral Stenosis\nPercutaneous mitral balloon valvuloplasty is preferred for pliable valves.\n",
        )
        mcqs = [
            {
                "question": "Which procedure is preferred for pliable mitral stenosis valves?",
                "options": [
                    "Percutaneous mitral balloon valvuloplasty",
                    "Aortic valve replacement",
                    "Pericardiocentesis",
                    "CABG",
                ],
                "answer_index": 0,
                "explanation": "Pliable valves respond well to balloon valvuloplasty.",
                "source": "cardio.md · Mitral Stenosis",
            }
        ]
        fenced = f"```json\n{json.dumps(mcqs)}\n```"
        fake_reply = ChatResponse(
            reply=fenced,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            is_demo=False,
            mode="auto",
        )

        with mock.patch("backend.app.services.academy.generator.get_reply", return_value=fake_reply):
            res = academy_routes.create_study_material(
                academy_routes.AcademyGenerateRequest(kind="mcq", document_ids=[doc["id"]], count=1)
            )

        self.assertEqual(len(res["item"]["content"]["items"]), 1)
        self.assertEqual(res["item"]["content"]["items"][0]["answer_index"], 0)


if __name__ == "__main__":
    unittest.main()
