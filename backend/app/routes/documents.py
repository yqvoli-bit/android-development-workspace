"""Document upload, listing, inspection, and deletion endpoints."""
from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.services.documents.extractor import (
    DocumentExtractionError,
    MAX_UPLOAD_BYTES,
)
from backend.app.services.documents.store import (
    delete_document,
    get_document,
    get_document_chunks,
    ingest_document,
    list_documents,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", status_code=201)
async def upload_document(file: UploadFile = File(...)) -> dict:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        doc = ingest_document(file.filename or "", data)
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return {"document": doc}


@router.get("")
def get_all_documents() -> dict:
    return {"documents": list_documents()}


@router.get("/{document_id}")
def get_single_document(document_id: str) -> dict:
    doc = get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {
        "document": doc,
        "chunks": get_document_chunks(document_id),
    }


@router.delete("/{document_id}")
def remove_document(document_id: str) -> dict:
    if not delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted": True, "id": document_id}
