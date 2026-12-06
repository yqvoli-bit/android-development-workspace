"""Backup export/import tests. No network calls."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.backup import BackupError, export_backup, import_backup
from backend.app.services.memory import database
from backend.app.services.memory.conversations import (
    add_message,
    create_conversation,
    get_conversation,
)
from backend.app.services.memory.store import add_memory, list_memories


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = mock.patch.object(
            database, "DATABASE_PATH", Path(self.tmp.name) / "backup.db"
        )
        self.db_patch.start()
        database.init_database()

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_export_contains_schema_and_user_data(self):
        conversation = create_conversation("Study plan")
        add_message(conversation["id"], "user", "What is SIADH?")
        add_memory("goal", "Pass the exam", is_confirmed=True)

        data = export_backup()

        self.assertEqual(data["schema"], "lailu-backup-v1")
        self.assertEqual(len(data["tables"]["conversations"]["rows"]), 1)
        self.assertEqual(len(data["tables"]["messages"]["rows"]), 1)
        self.assertEqual(len(data["tables"]["memories"]["rows"]), 1)
        self.assertNotIn("API_KEY", str(data))

    def test_import_restores_exported_rows(self):
        conversation = create_conversation("Study plan")
        add_message(conversation["id"], "user", "What is SIADH?")
        add_memory("goal", "Pass the exam", is_confirmed=True)
        exported = export_backup()

        with mock.patch.object(
            database, "DATABASE_PATH", Path(self.tmp.name) / "restored.db"
        ):
            database.init_database()
            result = import_backup(exported)
            self.assertEqual(result["imported"]["conversations"], 1)
            self.assertEqual(result["imported"]["messages"], 1)
            restored = get_conversation(conversation["id"])
            self.assertEqual(restored["messages"][0]["content"], "What is SIADH?")
            self.assertEqual([m["content"] for m in list_memories()], ["Pass the exam"])

    def test_import_rejects_other_files(self):
        for bad in ({}, {"schema": "other"}, {"schema": "lailu-backup-v1"}):
            with self.subTest(bad=bad), self.assertRaises(BackupError):
                import_backup(bad)

    def test_import_rejects_invalid_rows(self):
        payload = {
            "schema": "lailu-backup-v1",
            "tables": {"memories": {"columns": ["id"], "rows": ["not-an-object"]}},
        }
        with self.assertRaises(BackupError):
            import_backup(payload)

    def test_import_is_idempotent(self):
        add_memory("goal", "Pass the exam", is_confirmed=True)
        exported = export_backup()

        with mock.patch.object(
            database, "DATABASE_PATH", Path(self.tmp.name) / "twice.db"
        ):
            database.init_database()
            import_backup(exported)
            second = import_backup(exported)
            self.assertEqual(second["imported"]["memories"], 1)
            self.assertEqual(len(list_memories()), 1)


if __name__ == "__main__":
    unittest.main()
