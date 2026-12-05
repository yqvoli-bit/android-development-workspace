"""Tests for Phase 7 document extraction, chunking, SQLite storage, and citations."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from docx import Document as DocxDocument
from pypdf import PdfWriter

from backend.app.services.documents.extractor import (
    DocumentExtractionError,
    MAX_UPLOAD_BYTES,
    sanitize_filename,
)
from backend.app.services.documents.store import (
    build_document_context,
    delete_document,
    get_document,
    get_document_chunks,
    ingest_document,
    list_documents,
    search_document_chunks,
)
from backend.app.services.memory import database


def _make_docx_bytes() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Renal Physiology", level=1)
    doc.add_paragraph("The nephron is the functional unit of the kidney.")
    doc.add_heading("Glomerular Filtration", level=2)
    doc.add_paragraph("Normal GFR is approximately 120 mL/min in healthy adults.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class DocumentStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = mock.patch.object(database, "DATABASE_PATH", Path(self.tmp.name) / "test.db")
        self.db_patch.start()
        database.init_database()

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_sanitize_filename_strips_paths(self):
        self.assertEqual(sanitize_filename("../../secret/notes.txt"), "notes.txt")
        self.assertEqual(sanitize_filename(r"C:\fakepath\lecture.md"), "lecture.md")
        with self.assertRaises(DocumentExtractionError):
            sanitize_filename("   ")

    def test_rejects_unsupported_empty_and_oversized_files(self):
        with self.assertRaises(DocumentExtractionError) as ctx_type:
            ingest_document("malware.exe", b"fakeexe")
        self.assertEqual(ctx_type.exception.status_code, 415)

        with self.assertRaises(DocumentExtractionError) as ctx_empty:
            ingest_document("empty.txt", b"")
        self.assertEqual(ctx_empty.exception.status_code, 400)

        with mock.patch("backend.app.services.documents.extractor.MAX_UPLOAD_BYTES", 100):
            with self.assertRaises(DocumentExtractionError) as ctx_big:
                ingest_document("huge.txt", b"a" * 101)
        self.assertEqual(ctx_big.exception.status_code, 413)

    def test_ingest_markdown_preserves_sections_and_deletes_cleanly(self):
        md = (
            "# Cardiology Notes\n"
            "Aortic dissection presents with sudden tearing chest pain.\n\n"
            "## Management\n"
            "Intravenous beta-blockers reduce shear stress before vasodilators.\n"
        ).encode("utf-8")

        doc = ingest_document("cardiology.md", md)
        self.assertEqual(doc["filename"], "cardiology.md")
        self.assertEqual(doc["file_type"], "md")
        self.assertEqual(doc["chunk_count"], 2)

        chunks = get_document_chunks(doc["id"])
        self.assertEqual(chunks[0]["section_label"], "Cardiology Notes")
        self.assertEqual(chunks[1]["section_label"], "Management")

        hits = search_document_chunks("How do intravenous beta-blockers help management?")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["citation"], "cardiology.md · Management")

        ctx = build_document_context(hits)
        self.assertIn("cardiology.md · Management", ctx)

        self.assertTrue(delete_document(doc["id"]))
        self.assertIsNone(get_document(doc["id"]))
        self.assertEqual(get_document_chunks(doc["id"]), [])
        self.assertEqual(list_documents(), [])

    def test_ingest_docx_extracts_headings_and_paragraphs(self):
        doc = ingest_document("nephrology.docx", _make_docx_bytes())
        self.assertEqual(doc["file_type"], "docx")
        hits = search_document_chunks("What is normal GFR?")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["citation"], "nephrology.docx · Glomerular Filtration")
        self.assertIn("120 mL/min", hits[0]["content"])

    def test_blank_pdf_is_rejected_with_clear_error(self):
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        writer.write(buf)

        with self.assertRaises(DocumentExtractionError) as ctx:
            ingest_document("scan.pdf", buf.getvalue())
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("No extractable text", ctx.exception.message)


if __name__ == "__main__":
    unittest.main()
