"""SQLite persistence for Academy study sets."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from backend.app.services.memory.database import get_connection, init_database


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_item(row) -> dict:
    item = dict(row)
    item["document_ids"] = json.loads(item.pop("document_ids_json"))
    item["source_names"] = json.loads(item.pop("source_names_json"))
    item["content"] = json.loads(item.pop("content_json"))
    return item


def save_study_item(
    *,
    kind: str,
    title: str,
    document_ids: list[str],
    source_names: list[str],
    content: dict,
    provider: str = "",
    model: str = "",
) -> dict:
    init_database()
    item_id = str(uuid.uuid4())
    created_at = _now_iso()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO study_items (
                id, kind, title, document_ids_json, source_names_json,
                content_json, provider, model, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                kind,
                title[:200],
                json.dumps(document_ids),
                json.dumps(source_names),
                json.dumps(content),
                provider,
                model,
                created_at,
            ),
        )
    return get_study_item(item_id)


def list_study_items(kind: str | None = None) -> list[dict]:
    init_database()
    sql = """
        SELECT id, kind, title, document_ids_json, source_names_json,
               content_json, provider, model, created_at
        FROM study_items
    """
    params: list = []
    if kind:
        sql += " WHERE kind = ?"
        params.append(kind)
    sql += " ORDER BY created_at DESC"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_item(r) for r in rows]


def get_study_item(item_id: str) -> dict | None:
    init_database()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, kind, title, document_ids_json, source_names_json,
                   content_json, provider, model, created_at
            FROM study_items
            WHERE id = ?
            """,
            (item_id,),
        ).fetchone()
    return _row_to_item(row) if row else None


def delete_study_item(item_id: str) -> bool:
    init_database()
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM study_items WHERE id = ?", (item_id,))
    return cursor.rowcount > 0
