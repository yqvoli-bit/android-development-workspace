"""SQLite storage, keyword retrieval, and verified citation formatting for documents."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from backend.app.services.documents.extractor import (
    DocumentExtractionError,
    chunk_segments,
    extract_segments,
    sanitize_filename,
)
from backend.app.services.memory.database import get_connection, init_database

_STOPWORDS = frozenset({
    "is", "in", "of", "to", "on", "at", "by", "as", "or", "an", "it", "be", "the", "and", "for", "that", "this", "with", "from", "what", "when", "where",
    "which", "who", "whom", "whose", "why", "how", "are", "was", "were", "been",
    "have", "has", "had", "does", "did", "can", "could", "would", "should", "will",
    "shall", "may", "might", "must", "about", "into", "over", "under", "between",
    "please", "tell", "explain", "summarize", "give", "show", "find",
})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ingest_document(filename: str, data: bytes) -> dict:
    """Validate, extract, chunk, and persist an uploaded document in SQLite."""
    init_database()
    safe_name = sanitize_filename(filename)
    segments, page_count = extract_segments(safe_name, data)
    chunks = chunk_segments(segments)
    if not chunks:
        raise DocumentExtractionError(400, "Document produced no indexable text chunks.")

    doc_id = str(uuid.uuid4())
    created_at = _now_iso()
    file_type = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else "txt"

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, filename, file_type, byte_size, page_count, chunk_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (doc_id, safe_name, file_type, len(data), page_count, len(chunks), created_at),
        )
        conn.executemany(
            """
            INSERT INTO document_chunks (id, document_id, chunk_index, page_number, section_label, content)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    str(uuid.uuid4()),
                    doc_id,
                    chunk.chunk_index,
                    chunk.page_number,
                    chunk.section_label,
                    chunk.content,
                )
                for chunk in chunks
            ],
        )

    return get_document(doc_id)


def list_documents() -> list[dict]:
    init_database()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, file_type, byte_size, page_count, chunk_count, created_at
            FROM documents
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_document(document_id: str) -> dict | None:
    init_database()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, filename, file_type, byte_size, page_count, chunk_count, created_at
            FROM documents
            WHERE id = ?
            """,
            (document_id,),
        ).fetchone()
    return dict(row) if row else None


def get_document_chunks(document_id: str) -> list[dict]:
    init_database()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, document_id, chunk_index, page_number, section_label, content
            FROM document_chunks
            WHERE document_id = ?
            ORDER BY chunk_index ASC
            """,
            (document_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_document(document_id: str) -> bool:
    init_database()
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    return cursor.rowcount > 0


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]{2,}", text.casefold())
    return [t for t in tokens if t not in _STOPWORDS]


def search_document_chunks(
    query: str,
    *,
    document_ids: list[str] | None = None,
    limit: int = 4,
) -> list[dict]:
    """Retrieve the highest-scoring document chunks matching the query."""
    init_database()
    terms = _tokenize(query)
    if not terms:
        return []

    sql = """
        SELECT c.id, c.document_id, c.chunk_index, c.page_number, c.section_label, c.content,
               d.filename
        FROM document_chunks c
        JOIN documents d ON d.id = c.document_id
    """
    params: list = []
    if document_ids:
        placeholders = ",".join("?" for _ in document_ids)
        sql += f" WHERE c.document_id IN ({placeholders})"
        params.extend(document_ids)

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()

    scored: list[tuple[float, dict]] = []
    unique_terms = set(terms)
    for row in rows:
        item = dict(row)
        haystack = f"{item['filename']} {item.get('section_label') or ''} {item['content']}".casefold()
        hits = sum(1 for term in unique_terms if term in haystack)
        if hits == 0:
            continue
        freq = sum(haystack.count(term) for term in unique_terms)
        score = hits * 10.0 + min(freq, 15) * 0.5
        item["score"] = round(score, 2)
        item["citation"] = format_citation(item)
        scored.append((score, item))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["chunk_index"]))
    return [item for _, item in scored[:limit]]


def format_citation(chunk: dict) -> str:
    """Format a human-readable source citation from verified chunk metadata."""
    filename = chunk["filename"]
    section = chunk.get("section_label")
    page = chunk.get("page_number")
    if section and page and page > 1 and section != f"Page {page}":
        return f"{filename} · {section} (p. {page})"
    if page and page > 1:
        return f"{filename} · p. {page}"
    if section:
        return f"{filename} · {section}"
    return filename


def build_document_context(chunks: list[dict]) -> str | None:
    """Build system context instructing the AI to ground answers strictly in retrieved chunks."""
    if not chunks:
        return None
    lines = [
        "Retrieved user document excerpts (use only these facts when citing documents; never invent sources or page numbers):",
    ]
    for idx, chunk in enumerate(chunks, start=1):
        lines.append(f"[{idx}] Source: {chunk['citation']}\n{chunk['content']}")
    return "\n\n".join(lines)
