"""Pydantic request/response models."""
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    environment: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: Literal["auto", "manual"] = "auto"
    provider: str | None = Field(default=None, max_length=64, pattern=r"^[a-z0-9_-]+$")
    model: str | None = Field(default=None, max_length=128)
    conversation_id: str | None = Field(default=None, max_length=128)
    document_ids: list[str] | None = Field(default=None, max_length=20)
    persona: str = Field(default="companion", max_length=32)
    collab_mode: Literal["normal", "enhanced", "deep_research", "coding_review"] = "normal"


class ChatResponse(BaseModel):
    reply: str
    provider: str
    model: str
    is_demo: bool
    is_offline: bool = False
    mode: Literal["auto", "manual"]
    conversation_id: str | None = None
    memory_ids: list[str] = Field(default_factory=list)
    memory_used: list[dict] = Field(default_factory=list)
    sources_used: list[dict] = Field(default_factory=list)
    task_category: str = "general"
    task_confidence: float = 0.0
    selection_reason: str = ""
    capability_score: float | None = None
    notices: list[str] = Field(default_factory=list)


class ProviderStatus(BaseModel):
    id: str
    name: str
    configured: bool
    available: bool
    models: list[str]
    reason: str | None


class ProvidersResponse(BaseModel):
    providers: list[ProviderStatus]
    priority: list[str]


class ModelInfo(BaseModel):
    provider: str
    model: str


class ModelsResponse(BaseModel):
    models: list[ModelInfo]
