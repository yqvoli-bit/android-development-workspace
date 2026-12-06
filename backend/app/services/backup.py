"""Backup export and import for Lailu's local SQLite user data.

Only user-authored data is included. API keys, .env values, telemetry and
cached provider responses are never exported.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend.app.services.memory.database import get_connection, init_database

BACKUP_SCHEMA = "lailu-backup-v1"
USER_TABLES = (
    "conversations",
    "messages",
    "memories",
    "documents",
    "document_chunks",
    "study_items",
    "agent_action_log",
)
MAX_ROWS_PER_TABLE = 50000


class BackupError(ValueError):
    """Raised when a backup payload is invalid or unsafe to import."""


def _table_columns(conn, table: str) -> list[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return [row[1] for row in rows]


def export_backup() -> dict:
    """Return every user table as plain rows, keyed by table name."""
    init_database()
    tables: dict[str, dict] = {}
    with get_connection() as conn:
        for table in USER_TABLES:
            columns = _table_columns(conn, table)
            if not columns:
                tables[table] = {"columns": [], "rows": []}
                continue
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            tables[table] = {
                "columns": columns,
                "rows": [dict(row) for row in rows],
            }
    return {
        "schema": BACKUP_SCHEMA,
        "app": "Lailu",
        "version": "0.2.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tables": tables,
    }


def import_backup(payload: dict) -> dict:
    """Restore rows from a backup file. Existing rows with the same id are replaced."""
    if not isinstance(payload, dict) or payload.get("schema") != BACKUP_SCHEMA:
        raise BackupError("Not a Lailu backup file.")
    tables = payload.get("tables")
    if not isinstance(tables, dict):
        raise BackupError("Backup file has no tables.")

    init_database()
    imported: dict[str, int] = {}
    with get_connection() as conn:
        for table in USER_TABLES:
            entry = tables.get(table)
            if entry is None:
                imported[table] = 0
                continue
            if not isinstance(entry, dict):
                raise BackupError(f"Backup table '{table}' is malformed.")
            rows = entry.get("rows") or []
            if not isinstance(rows, list) or len(rows) > MAX_ROWS_PER_TABLE:
                raise BackupError(f"Backup table '{table}' has an invalid row list.")
            columns = _table_columns(conn, table)
            if not columns:
                imported[table] = 0
                continue
            placeholders = ", ".join("?" for _ in columns)
            sql = (
                f"INSERT OR REPLACE INTO {table} "
                f"({', '.join(columns)}) VALUES ({placeholders})"
            )
            count = 0
            for row in rows:
                if not isinstance(row, dict):
                    raise BackupError(f"Backup table '{table}' contains a non-object row.")
                try:
                    conn.execute(sql, [row.get(column) for column in columns])
                except sqlite3.Error as exc:
                    raise BackupError(
                        f"Could not import '{table}': {exc}"
                    ) from None
                count += 1
            imported[table] = count
    return {"imported": imported}
