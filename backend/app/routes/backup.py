"""Local backup endpoints. Never returns or accepts API keys or .env values."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from backend.app.services.backup import BackupError, export_backup, import_backup

router = APIRouter(prefix="/api/backup", tags=["backup"])


@router.get("/export")
def export_data() -> JSONResponse:
    payload = export_backup()
    stamp = payload["created_at"][:19].replace(":", "-")
    return JSONResponse(
        payload,
        headers={
            "Content-Disposition": f'attachment; filename="lailu-backup-{stamp}.json"'
        },
    )


@router.post("/import")
def import_data(payload: dict) -> dict:
    try:
        return import_backup(payload)
    except BackupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
