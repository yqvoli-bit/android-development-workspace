"""Conversation and message persistence services."""

from datetime import datetime, timezone
from uuid import uuid4

from backend.app.services.memory.database import get_connection


def now():
    return datetime.now(timezone.utc).isoformat()


def create_conversation(title="New conversation"):
    conversation_id = str(uuid4())
    timestamp = now()

    with get_connection() as db:
        db.execute(
            """
            INSERT INTO conversations (id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, title, timestamp, timestamp),
        )

    return get_conversation(conversation_id)


def list_conversations():
    with get_connection() as db:
        rows = db.execute(
            """
            SELECT c.id, c.title, c.created_at, c.updated_at,
                   COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            GROUP BY c.id
            ORDER BY c.updated_at DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_conversation(conversation_id):
    with get_connection() as db:
        conversation = db.execute(
            "SELECT * FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()

        if conversation is None:
            return None

        messages = db.execute(
            """
            SELECT id, role, content, provider, model, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at, rowid
            """,
            (conversation_id,),
        ).fetchall()

    result = dict(conversation)
    result["messages"] = [dict(row) for row in messages]
    return result


def add_message(conversation_id, role, content, provider=None, model=None):
    if role not in ("user", "assistant"):
        raise ValueError("Role must be user or assistant.")

    message_id = str(uuid4())
    timestamp = now()

    with get_connection() as db:
        exists = db.execute(
            "SELECT id FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()

        if exists is None:
            raise ValueError("Conversation not found.")

        db.execute(
            """
            INSERT INTO messages
            (id, conversation_id, role, content, provider, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (message_id, conversation_id, role, content, provider, model, timestamp),
        )

        db.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (timestamp, conversation_id),
        )

        if role == "user":
            count = db.execute(
                "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()[0]

            if count == 1:
                title = content.strip().replace("\n", " ")[:50]
                if title:
                    db.execute(
                        "UPDATE conversations SET title = ? WHERE id = ?",
                        (title, conversation_id),
                    )

    return message_id


def rename_conversation(conversation_id, title):
    title = title.strip()
    if not title:
        raise ValueError("Title cannot be empty.")

    with get_connection() as db:
        cursor = db.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (title[:100], now(), conversation_id),
        )
        return cursor.rowcount > 0


def delete_conversation(conversation_id):
    with get_connection() as db:
        cursor = db.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,),
        )
        return cursor.rowcount > 0
