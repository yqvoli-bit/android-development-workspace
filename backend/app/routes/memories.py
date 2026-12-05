"""Long-term memory API routes."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.services.memory import store

router = APIRouter(prefix="/api/memories", tags=["memories"])


class MemoryCreate(BaseModel):
    category: str
    content: str = Field(min_length=1, max_length=2000)
    source: str = "user"
    is_confirmed: bool = False
    is_pinned: bool = False
    expires_at: str | None = None


class MemorySuggestion(BaseModel):
    category: str = "other"
    content: str = Field(min_length=1, max_length=2000)


class DuplicateCheck(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class MemoryUpdate(BaseModel):
    category: str | None = None
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    is_pinned: bool | None = None
    is_confirmed: bool | None = None
    expires_at: str | None = None


@router.post("")
def create_memory(payload: MemoryCreate):
    try:
        return store.add_memory(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/suggestions")
def create_suggestion(payload: MemorySuggestion):
    """Create an unapproved suggestion; it cannot enter AI context yet."""
    try:
        return store.add_memory(
            category=payload.category,
            content=payload.content,
            source="suggestion",
            is_confirmed=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/check-duplicate")
def check_duplicate(payload: DuplicateCheck):
    return {
        "duplicate": store.find_duplicate_memory(payload.content)
    }


@router.get("/search")
def search_memories(q: str):
    return {"memories": store.search_memories(q)}


@router.get("")
def get_memories(category: str | None = None):
    return {"memories": store.list_memories(category)}


@router.get("/{memory_id}")
def get_memory(memory_id: str):
    memory = store.get_memory(memory_id)
    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")
    return memory


@router.patch("/{memory_id}")
def edit_memory(memory_id: str, payload: MemoryUpdate):
    try:
        memory = store.update_memory(
            memory_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")

    return memory


@router.delete("/{memory_id}")
def remove_memory(memory_id: str):
    if not store.delete_memory(memory_id):
        raise HTTPException(status_code=404, detail="Memory not found")

    return {"deleted": True, "id": memory_id}
