"""Limited offline features using existing local SQLite data."""
import re

from backend.app.services.memory.conversations import get_conversation, list_conversations
from backend.app.services.memory.database import get_connection
from backend.app.services.memory.retrieval import retrieve_relevant_memories


def _extract_terms(text: str, ignored: set[str]) -> set[str]:
    return {
        word
        for word in re.findall(r"[\w-]+", text)
        if len(word) >= 3 and word not in ignored
    }


def _search_documents_offline(text: str) -> str:
    list_only = any(
        x in text
        for x in (
            "list my documents",
            "list documents",
            "show my documents",
            "uploaded documents",
            "show my files",
            "list my files",
        )
    )
    ignored = {
        "search", "find", "document", "documents", "file", "files",
        "uploaded", "show", "list", "about", "for", "the", "with",
        "from", "that", "this", "what", "into",
    }
    terms = _extract_terms(text, ignored)

    with get_connection() as conn:
        if list_only or not terms:
            rows = conn.execute(
                """
                SELECT filename, file_type, page_count
                FROM documents
                ORDER BY created_at DESC
                LIMIT 10
                """
            ).fetchall()
            if not rows:
                return "There are no uploaded documents in the local database yet."
            lines = ["Your uploaded documents:", ""]
            for filename, file_type, page_count in rows:
                lines.append(f"• {filename} ({file_type}, {page_count} pages)")
            return "\n".join(lines)

        rows = conn.execute(
            """
            SELECT d.filename, c.page_number, c.content
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            """
        ).fetchall()

    matches = []
    for filename, page_number, content in rows:
        haystack = f"{filename} {content}".casefold()
        hits = sum(term in haystack for term in terms)
        if hits:
            matches.append((hits, filename, page_number, str(content)))

    matches.sort(key=lambda x: x[0], reverse=True)
    if not matches:
        return "No matching passage was found in your uploaded documents."

    lines = ["Matching passages in your uploaded documents:", ""]
    for _, filename, page_number, content in matches[:5]:
        page_label = f" (p. {page_number})" if page_number else ""
        snippet = " ".join(content.split())[:220]
        lines.append(f"• {filename}{page_label}: {snippet}")
    lines.append("\nThis is a local keyword search, not an AI-generated answer.")
    return "\n".join(lines)


def _search_academy_offline(text: str) -> str:
    ignored = {
        "search", "find", "academy", "study", "sets", "set", "items",
        "item", "show", "list", "saved", "about", "for", "the", "with",
        "from", "that", "this", "flashcards", "flashcard", "mcq", "mcqs",
        "summary", "summaries", "guide", "guides",
    }
    terms = _extract_terms(text, ignored)

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT kind, title, source_names_json, content_json
            FROM study_items
            ORDER BY created_at DESC
            """
        ).fetchall()

    if not rows:
        return "There are no saved Academy study items in the local database yet."

    if not terms:
        lines = ["Your latest saved Academy study items:", ""]
        for kind, title, _, _ in rows[:8]:
            lines.append(f"• [{kind}] {title}")
        return "\n".join(lines)

    matches = []
    for kind, title, sources, content in rows:
        haystack = f"{kind} {title} {sources} {content}".casefold()
        hits = sum(term in haystack for term in terms)
        if hits:
            matches.append((hits, kind, title))

    matches.sort(key=lambda x: x[0], reverse=True)
    if not matches:
        return "No matching saved Academy study item was found."

    lines = ["Matching saved Academy study items:", ""]
    for _, kind, title in matches[:6]:
        lines.append(f"• [{kind}] {title}")
    lines.append("\nThis is a local keyword search, not an AI-generated answer.")
    return "\n".join(lines)


def generate_offline_reply(message: str) -> str:
    text = message.casefold()

    try:
        # Search approved memories only.
        memory_request = any(
            x in text
            for x in (
                "what do you remember",
                "what do you know about",
                "show my memories",
                "search my memories",
                "saved memories",
                "what have i asked you to remember",
            )
        )

        if memory_request:
            memories = retrieve_relevant_memories(message, limit=6)
            if not memories:
                return (
                    "I couldn't find a relevant approved saved memory. "
                    "Unapproved suggestions are excluded from offline search. "
                    "This is keyword-based search, not AI reasoning."
                )

            lines = ["I found these approved saved memories:", ""]
            for item in memories:
                lines.append(
                    f"• [{item.get('category', 'other')}] "
                    f"{str(item.get('content', ''))[:1000]}"
                )
            lines.append("\nThis is a local keyword search, not an AI-generated answer.")
            return "\n".join(lines)

        # Search or list uploaded documents.
        doc_request = any(
            x in text
            for x in (
                "my documents",
                "uploaded documents",
                "list documents",
                "search documents",
                "in my documents",
                "show my files",
                "list my files",
            )
        )
        if doc_request:
            return _search_documents_offline(text)

        # Search or list saved Academy study items.
        academy_request = any(
            x in text
            for x in (
                "academy",
                "study sets",
                "study items",
                "my study",
                "saved flashcards",
                "saved mcq",
                "saved study",
            )
        )
        if academy_request:
            return _search_academy_offline(text)

        # List recent conversations.
        recent_request = any(
            x in text
            for x in (
                "recent conversations",
                "my recent chats",
                "conversation history",
                "show my conversations",
                "list my conversations",
            )
        )

        if recent_request:
            conversations = list_conversations()[:8]
            if not conversations:
                return "There are no saved conversations in the local database yet."

            lines = ["Your latest saved conversations:", ""]
            for item in conversations:
                title = str(item.get("title") or "Untitled")[:100]
                count = int(item.get("message_count") or 0)
                lines.append(f"• {title} — {count} messages")
            return "\n".join(lines)

        # Search conversations by keyword.
        search_request = any(
            x in text
            for x in (
                "find a conversation",
                "find the conversation",
                "search my conversations",
                "find my chat",
            )
        )

        if search_request:
            ignored = {
                "find", "conversation", "conversations", "search",
                "chat", "about", "the", "for", "with", "that", "my",
            }
            terms = _extract_terms(text, ignored)
            if not terms:
                return "Please include a topic or keyword to search for."

            matches = []
            for item in list_conversations():
                conversation = get_conversation(item["id"])
                if not conversation:
                    continue

                content = str(conversation.get("title", "")) + " "
                content += " ".join(
                    str(m.get("content", ""))
                    for m in conversation.get("messages", [])
                )
                content = content.casefold()
                hits = sum(term in content for term in terms)
                if hits:
                    matches.append((hits, item))

            matches.sort(key=lambda x: x[0], reverse=True)
            if not matches:
                return "No matching saved conversation was found."

            lines = ["Matching saved conversations:", ""]
            for _, item in matches[:6]:
                lines.append(
                    f"• {item.get('title', 'Untitled')} "
                    f"(ID: {item['id']})"
                )
            return "\n".join(lines)

    except Exception:
        return "The offline assistant couldn't access its local data. Please try again."

    return (
        "I'm in offline mode. I can currently search approved saved memories, "
        "uploaded documents, saved Academy study items, and saved conversations. "
        "General questions, reasoning, research, coding, and new content require "
        "an available AI provider. No cloud AI response was generated."
    )
