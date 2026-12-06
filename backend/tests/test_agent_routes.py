"""Tests for the approval-gated agent API surface."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from backend.app.routes import agents
from backend.app.services.agents.approval_gate import init_agent_log_table
from backend.app.services.memory import database


class AgentRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = Path(self.tmp.name) / "agent_routes.db"
        self.patch = mock.patch.object(database, "DATABASE_PATH", self.db_file)
        self.patch.start()
        init_agent_log_table()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_read_tool_is_listed(self):
        response = agents.tools()
        names = [entry["name"] for entry in response["tools"]]
        self.assertIn("read_status", names)
        self.assertIn("read_status", [entry["name"] for entry in agents.get_gate().list_tools()])

    def test_read_tool_auto_approves_and_executes(self):
        action = agents.propose({"tool": "read_status", "arguments": {}})
        self.assertEqual(action["status"], "approved")
        executed = agents.action_execute(action["id"])
        self.assertEqual(executed["status"], "executed")
        self.assertEqual(executed["result"]["output"]["status"], "ok")

    def test_write_tool_requires_approval_before_execute(self):
        gate = agents.get_gate()
        gate.register_tool(
            "save_note_routes",
            lambda payload: "saved",
            risk_level="write",
            description="Save a note through the API",
        )
        action = agents.propose(
            {"tool": "save_note_routes", "arguments": {"text": "OBG swap"}}
        )
        self.assertEqual(action["status"], "pending")
        self.assertEqual(len(agents.actions()["actions"]), 1)

        with self.assertRaises(HTTPException) as ctx:
            agents.action_execute(action["id"])
        self.assertEqual(ctx.exception.status_code, 403)

        approved = agents.action_approve(action["id"])
        self.assertEqual(approved["status"], "approved")
        executed = agents.action_execute(action["id"])
        self.assertEqual(executed["status"], "executed")
        self.assertEqual(executed["result"]["output"], "saved")

    def test_rejected_action_cannot_execute(self):
        gate = agents.get_gate()
        gate.register_tool(
            "delete_thing_routes",
            lambda payload: "deleted",
            risk_level="system",
            description="Delete through the API",
        )
        action = agents.propose({"tool": "delete_thing_routes", "arguments": {}})
        rejected = agents.action_reject(action["id"])
        self.assertEqual(rejected["status"], "rejected")

        with self.assertRaises(HTTPException) as ctx:
            agents.action_execute(action["id"])
        self.assertEqual(ctx.exception.status_code, 403)

    def test_unknown_tool_and_action_return_404(self):
        with self.assertRaises(HTTPException) as ctx:
            agents.propose({"tool": "missing_tool", "arguments": {}})
        self.assertEqual(ctx.exception.status_code, 404)

        with self.assertRaises(HTTPException) as ctx:
            agents.action_detail("does-not-exist")
        self.assertEqual(ctx.exception.status_code, 404)
