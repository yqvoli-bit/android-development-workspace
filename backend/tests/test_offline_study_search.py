"""Tests for offline Academy study item and uploaded document search."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.memory import database
from backend.app.services.offline.assistant import generate_offline_reply


class OfflineStudyAndDocSearchTests(unittest.TestCase):
    def test_offline_document_search_returns_matching_excerpt(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "offline_docs.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                database.init_database()
                with database.get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO documents (id, filename, file_type, byte_size, page_count, chunk_count, created_at)
                        VALUES ('d1', 'obg_notes.pdf', 'pdf', 1024, 12, 1, '2026-12-01T00:00:00Z')
                        """
                    )
                    conn.execute(
                        """
                        INSERT INTO document_chunks (id, document_id, chunk_index, page_number, section_label, content)
                        VALUES ('c1', 'd1', 0, 4, 'Placenta', 'Abruptio placentae presents with painful bleeding.')
                        """
                    )
                    conn.commit()

                reply = generate_offline_reply("Search my documents for abruptio placentae")
                self.assertIn("obg_notes.pdf", reply)
                self.assertIn("p. 4", reply)
                self.assertIn("Abruptio placentae", reply)

    def test_offline_document_list(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "offline_doclist.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                database.init_database()
                with database.get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO documents (id, filename, file_type, byte_size, page_count, chunk_count, created_at)
                        VALUES ('d1', 'neet_bio.pdf', 'pdf', 2048, 30, 5, '2026-12-01T00:00:00Z')
                        """
                    )
                    conn.commit()

                reply = generate_offline_reply("List my documents")
                self.assertIn("neet_bio.pdf", reply)
                self.assertIn("30 pages", reply)

    def test_offline_academy_search_and_list(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "offline_academy.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                database.init_database()
                with database.get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO study_items (id, kind, title, document_ids_json, source_names_json, content_json, created_at)
                        VALUES ('s1', 'mcq', 'SIADH and Hyponatremia Drill', '[]', '["medicine.pdf"]', '{"q": "SIADH"}', '2026-12-01T00:00:00Z')
                        """
                    )
                    conn.commit()

                search_reply = generate_offline_reply("Search academy for SIADH")
                self.assertIn("[mcq] SIADH and Hyponatremia Drill", search_reply)

                list_reply = generate_offline_reply("Show my study sets")
                self.assertIn("SIADH and Hyponatremia Drill", list_reply)


if __name__ == "__main__":
    unittest.main()
