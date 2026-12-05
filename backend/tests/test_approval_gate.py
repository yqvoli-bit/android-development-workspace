"""Tests for approval-gated agent and safe tool execution."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.agents.approval_gate import (
    ApprovalGate,
    ApprovalRequiredError,
)
from backend.app.services.memory import database


class ApprovalGateTests(unittest.TestCase):
    def test_write_tool_blocks_until_explicitly_approved(self):
        ran = []
        gate = ApprovalGate()
        gate.register_tool(
            "save_note",
            lambda p: ran.append(p["text"]) or "saved",
            risk_level="write",
            description="Save a note to disk",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "agent.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                action = gate.propose("save_note", {"text": "OBG duty swap"}, summary="Save duty note")
                self.assertEqual(action["status"], "pending")
                self.assertEqual(len(gate.list_pending()), 1)

                with self.assertRaises(ApprovalRequiredError):
                    gate.execute(action["id"])
                self.assertEqual(ran, [])

                approved = gate.approve(action["id"])
                self.assertEqual(approved["status"], "approved")

                executed = gate.execute(action["id"])
                self.assertEqual(executed["status"], "executed")
                self.assertEqual(executed["result"]["output"], "saved")
                self.assertEqual(ran, ["OBG duty swap"])

    def test_rejected_action_cannot_execute(self):
        gate = ApprovalGate()
        gate.register_tool("delete_file", lambda p: "deleted", risk_level="system")

        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "agent_reject.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                action = gate.propose("delete_file", {"path": "old.txt"})
                rejected = gate.reject(action["id"])
                self.assertEqual(rejected["status"], "rejected")

                with self.assertRaises(ApprovalRequiredError):
                    gate.execute(action["id"])

    def test_read_tool_auto_approves_and_logs(self):
        gate = ApprovalGate()
        gate.register_tool("read_status", lambda p: {"healthy": True}, risk_level="read")

        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "agent_read.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                action = gate.propose("read_status", {})
                self.assertEqual(action["status"], "approved")
                executed = gate.execute(action["id"])
                self.assertEqual(executed["status"], "executed")
                self.assertTrue(executed["result"]["output"]["healthy"])

    def test_unknown_tool_raises_value_error(self):
        gate = ApprovalGate()
        with self.assertRaises(ValueError):
            gate.propose("nonexistent_tool", {})


if __name__ == "__main__":
    unittest.main()
