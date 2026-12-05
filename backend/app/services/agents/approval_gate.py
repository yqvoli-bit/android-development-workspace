"""Approval-gated agent and tool execution layer with SQLite audit logging."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from backend.app.services.memory.database import get_connection

RISK_LEVELS = frozenset({"read", "write", "external", "system"})
AUTO_ALLOWED_RISKS = frozenset({"read"})

ToolHandler = Callable[[dict[str, Any]], Any]


class ApprovalRequiredError(PermissionError):
    """Raised when an action requires explicit user approval before execution."""


class ActionNotFoundError(LookupError):
    """Raised when an action id does not exist in the audit log."""


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    risk_level: str
    handler: ToolHandler


def init_agent_log_table() -> None:
    """Create the agent_action_log table if it does not exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_action_log (
                id TEXT PRIMARY KEY,
                tool_name TEXT NOT NULL,
                action_summary TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                status TEXT NOT NULL,
                result_json TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                decided_at TEXT DEFAULT '',
                executed_at TEXT DEFAULT ''
            )
            """
        )
        conn.commit()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApprovalGate:
    """Manages tool registration, human-in-the-loop approval, and safe execution."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register_tool(
        self,
        name: str,
        handler: ToolHandler,
        *,
        risk_level: str = "write",
        description: str = "",
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Tool name cannot be empty.")
        if risk_level not in RISK_LEVELS:
            raise ValueError(f"Invalid risk_level '{risk_level}'. Use one of: {sorted(RISK_LEVELS)}")
        self._tools[clean_name] = RegisteredTool(
            name=clean_name,
            description=description.strip(),
            risk_level=risk_level,
            handler=handler,
        )

    def list_tools(self) -> list[dict[str, str]]:
        return [
            {
                "name": t.name,
                "risk_level": t.risk_level,
                "description": t.description,
            }
            for t in self._tools.values()
        ]

    def propose(
        self,
        tool_name: str,
        payload: dict[str, Any] | None = None,
        *,
        summary: str = "",
    ) -> dict[str, Any]:
        """Record a proposed tool action. Read-only tools are auto-approved; others stay pending."""
        tool = self._tools.get(tool_name)
        if tool is None:
            raise ValueError(f"Unknown tool: {tool_name}")

        init_agent_log_table()
        action_id = f"act_{uuid.uuid4().hex[:12]}"
        now = _now_iso()
        status = "approved" if tool.risk_level in AUTO_ALLOWED_RISKS else "pending"
        decided_at = now if status == "approved" else ""
        payload_data = payload or {}
        action_summary = (summary or f"Run {tool.name}").strip()[:300]

        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO agent_action_log (
                    id, tool_name, action_summary, payload_json,
                    risk_level, status, result_json, created_at, decided_at, executed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, '')
                """,
                (
                    action_id,
                    tool.name,
                    action_summary,
                    json.dumps(payload_data, sort_keys=True),
                    tool.risk_level,
                    status,
                    now,
                    decided_at,
                ),
            )
            conn.commit()

        return self.get_action(action_id)

    def get_action(self, action_id: str) -> dict[str, Any]:
        init_agent_log_table()
        with get_connection() as conn:
            row = conn.execute(
                """
                SELECT id, tool_name, action_summary, payload_json, risk_level,
                       status, result_json, created_at, decided_at, executed_at
                FROM agent_action_log
                WHERE id = ?
                """,
                (action_id,),
            ).fetchone()
        if not row:
            raise ActionNotFoundError(f"Action not found: {action_id}")
        return {
            "id": row[0],
            "tool_name": row[1],
            "action_summary": row[2],
            "payload": json.loads(row[3] or "{}"),
            "risk_level": row[4],
            "status": row[5],
            "result": json.loads(row[6]) if row[6] else None,
            "created_at": row[7],
            "decided_at": row[8],
            "executed_at": row[9],
        }

    def list_pending(self) -> list[dict[str, Any]]:
        init_agent_log_table()
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id FROM agent_action_log
                WHERE status = 'pending'
                ORDER BY created_at ASC
                """
            ).fetchall()
        return [self.get_action(r[0]) for r in rows]

    def approve(self, action_id: str) -> dict[str, Any]:
        action = self.get_action(action_id)
        if action["status"] != "pending":
            raise ValueError(f"Only pending actions can be approved (current: {action['status']}).")
        with get_connection() as conn:
            conn.execute(
                "UPDATE agent_action_log SET status = 'approved', decided_at = ? WHERE id = ?",
                (_now_iso(), action_id),
            )
            conn.commit()
        return self.get_action(action_id)

    def reject(self, action_id: str) -> dict[str, Any]:
        action = self.get_action(action_id)
        if action["status"] != "pending":
            raise ValueError(f"Only pending actions can be rejected (current: {action['status']}).")
        with get_connection() as conn:
            conn.execute(
                "UPDATE agent_action_log SET status = 'rejected', decided_at = ? WHERE id = ?",
                (_now_iso(), action_id),
            )
            conn.commit()
        return self.get_action(action_id)

    def execute(self, action_id: str) -> dict[str, Any]:
        """Execute an approved action and log its result."""
        action = self.get_action(action_id)
        if action["status"] != "approved":
            raise ApprovalRequiredError(
                f"Action {action_id} cannot run in status '{action['status']}'. Explicit approval is required."
            )

        tool = self._tools.get(action["tool_name"])
        if tool is None:
            raise ValueError(f"Tool '{action['tool_name']}' is not registered.")

        now = _now_iso()
        try:
            output = tool.handler(action["payload"])
            with get_connection() as conn:
                conn.execute(
                    """
                    UPDATE agent_action_log
                    SET status = 'executed', result_json = ?, executed_at = ?
                    WHERE id = ?
                    """,
                    (json.dumps({"ok": True, "output": output}), now, action_id),
                )
                conn.commit()
        except Exception as exc:
            with get_connection() as conn:
                conn.execute(
                    """
                    UPDATE agent_action_log
                    SET status = 'failed', result_json = ?, executed_at = ?
                    WHERE id = ?
                    """,
                    (json.dumps({"ok": False, "error": str(exc)}), now, action_id),
                )
                conn.commit()
            raise

        return self.get_action(action_id)
