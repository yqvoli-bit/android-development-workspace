"""API endpoints for saved conversations."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.services.memory.conversations import (
    create_conversation,
    list_conversations,
    get_conversation,
    rename_conversation,
    delete_conversation,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class CreateConversationRequest(BaseModel):
    title: str | None = Field(default=None, max_length=100)


class RenameConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


@router.post("")
def create(payload: CreateConversationRequest):
    title = (payload.title or "").strip() or "New conversation"
    return create_conversation(title)


@router.get("")
def list_all():
    return {"conversations": list_conversations()}


@router.get("/{conversation_id}")
def get_one(conversation_id: str):
    conversation = get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.patch("/{conversation_id}")
def rename(conversation_id: str, payload: RenameConversationRequest):
    try:
        updated = rename_conversation(conversation_id, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    if not updated:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    return get_conversation(conversation_id)


@router.delete("/{conversation_id}")
def delete(conversation_id: str):
    if not delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True}
