"""Limited offline features using existing local SQLite data."""
import re

from backend.app.services.memory.retrieval import retrieve_relevant_memories
from backend.app.services.memory.conversations import list_conversations, get_conversation


def generate_offline_reply(message: str) -> str:
    text = message.casefold()

    try:
        # Search approved memories only.
        memory_request = any(x in text for x in (
            "what do you remember", "what do you know about",
            "show my memories", "search my memories", "saved memories",
            "what have i asked you to remember",
        ))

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

        # List recent conversations.
        recent_request = any(x in text for x in (
            "recent conversations", "my recent chats",
            "conversation history", "show my conversations",
            "list my conversations",
        ))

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
        search_request = any(x in text for x in (
            "find a conversation", "find the conversation",
            "search my conversations", "find my chat",
        ))

        if search_request:
            ignored = {
                "find", "conversation", "conversations", "search",
                "chat", "about", "the", "for", "with", "that", "my",
            }
            terms = {
                word for word in re.findall(r"[\w-]+", text)
                if len(word) >= 3 and word not in ignored
            }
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
        "list recent conversations, and find saved conversations by keyword. "
        "General questions, reasoning, research, coding, and new content require "
        "an available AI provider. No cloud AI response was generated."
    )
