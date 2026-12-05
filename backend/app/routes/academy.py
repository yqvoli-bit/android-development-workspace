"""Academy study workspace endpoints."""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.services.academy.generator import AcademyError, generate_study_item
from backend.app.services.academy.store import (
    delete_study_item,
    get_study_item,
    list_study_items,
)

router = APIRouter(prefix="/api/academy", tags=["academy"])


class AcademyGenerateRequest(BaseModel):
    kind: Literal["summary", "flashcards", "mcq", "study_guide"]
    document_ids: list[str] | None = Field(default=None, max_length=20)
    count: int = Field(default=5, ge=1, le=15)
    topic: str | None = Field(default=None, max_length=200)
    mode: Literal["auto", "manual"] = "auto"
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)


@router.post("/generate", status_code=201)
def create_study_material(payload: AcademyGenerateRequest) -> dict:
    try:
        item = generate_study_item(
            kind=payload.kind,
            document_ids=payload.document_ids,
            count=payload.count,
            topic=payload.topic,
            mode=payload.mode,
            provider=payload.provider,
            model=payload.model,
        )
    except AcademyError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return {"item": item}


@router.get("/items")
def get_all_study_items(kind: str | None = None) -> dict:
    return {"items": list_study_items(kind=kind)}


@router.get("/items/{item_id}")
def get_single_study_item(item_id: str) -> dict:
    item = get_study_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Study item not found.")
    return {"item": item}


@router.delete("/items/{item_id}")
def remove_study_item(item_id: str) -> dict:
    if not delete_study_item(item_id):
        raise HTTPException(status_code=404, detail="Study item not found.")
    return {"deleted": True, "id": item_id}
