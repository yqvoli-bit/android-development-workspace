"""Approval-gated agent tools: propose, review, approve, and execute."""
from typing import Any

from fastapi import APIRouter, HTTPException

from backend.app.core.config import settings
from backend.app.services.agents.approval_gate import (
    ActionNotFoundError,
    ApprovalGate,
    ApprovalRequiredError,
)

router = APIRouter(prefix="/api/agents", tags=["agents"])

_gate = ApprovalGate()


def get_gate() -> ApprovalGate:
    """Return the process-wide approval gate."""
    return _gate


def _read_status(_: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
        "environment": settings.env,
    }


_gate.register_tool(
    "read_status",
    _read_status,
    risk_level="read",
    description="Read the Lailu app status",
)


def _known_tool_names() -> set[str]:
    return {entry["name"] for entry in _gate.list_tools()}


@router.get("/tools")
def tools() -> dict[str, Any]:
    return {"tools": _gate.list_tools()}


@router.get("/actions")
def actions() -> dict[str, Any]:
    return {"actions": _gate.list_pending()}


@router.post("/actions")
def propose(payload: dict[str, Any]) -> dict[str, Any]:
    tool = str(payload.get("tool") or "").strip()
    if not tool:
        raise HTTPException(status_code=422, detail="A tool name is required.")
    if tool not in _known_tool_names():
        raise HTTPException(status_code=404, detail=f"Unknown tool: {tool}")
    arguments = payload.get("arguments") or {}
    if not isinstance(arguments, dict):
        raise HTTPException(status_code=422, detail="Arguments must be an object.")
    summary = payload.get("summary")
    if summary:
        return _gate.propose(tool, arguments, summary=summary)
    return _gate.propose(tool, arguments)


@router.get("/actions/{action_id}")
def action_detail(action_id: str) -> dict[str, Any]:
    try:
        return _gate.get_action(action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Action not found.") from exc


@router.post("/actions/{action_id}/approve")
def action_approve(action_id: str) -> dict[str, Any]:
    try:
        return _gate.approve(action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Action not found.") from exc


@router.post("/actions/{action_id}/reject")
def action_reject(action_id: str) -> dict[str, Any]:
    try:
        return _gate.reject(action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Action not found.") from exc


@router.post("/actions/{action_id}/execute")
def action_execute(action_id: str) -> dict[str, Any]:
    try:
        return _gate.execute(action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Action not found.") from exc
    except ApprovalRequiredError as exc:
        raise HTTPException(status_code=403, detail="Approval required before execution.") from exc
