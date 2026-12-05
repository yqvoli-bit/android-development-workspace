"""Grounded study material generation from uploaded documents."""
from __future__ import annotations

import json
import re

from backend.app.services.academy.store import save_study_item
from backend.app.services.chat_service import ChatServiceError, get_reply
from backend.app.services.documents.store import (
    format_citation,
    get_document,
    get_document_chunks,
    list_documents,
)

VALID_KINDS = frozenset({"summary", "flashcards", "mcq", "study_guide"})
MAX_CONTEXT_CHARS = 12000


class AcademyError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def _gather_source_context(document_ids: list[str] | None) -> tuple[list[str], list[str], str]:
    docs = []
    if document_ids:
        for doc_id in document_ids:
            doc = get_document(doc_id)
            if doc:
                docs.append(doc)
    else:
        docs = list_documents()

    if not docs:
        raise AcademyError(400, "Upload at least one document before generating Academy study materials.")

    used_ids: list[str] = []
    source_names: list[str] = []
    excerpt_blocks: list[str] = []
    total_chars = 0

    for doc in docs:
        used_ids.append(doc["id"])
        source_names.append(doc["filename"])
        chunks = get_document_chunks(doc["id"])
        for chunk in chunks:
            chunk["filename"] = doc["filename"]
            citation = format_citation(chunk)
            block = f"\n{chunk['content']}"
            if total_chars + len(block) > MAX_CONTEXT_CHARS and excerpt_blocks:
                break
            excerpt_blocks.append(block)
            total_chars += len(block)

    if not excerpt_blocks:
        raise AcademyError(400, "Selected documents contain no readable text chunks.")

    context = (
        "You are Lailu Academy, a strict study-material generator. "
        "Use ONLY the provided document excerpts below. Do not invent facts, numbers, or citations.\n\n"
        + "\n\n".join(excerpt_blocks)
    )
    return used_ids, source_names, context


def _build_prompt(kind: str, count: int, topic: str | None) -> str:
    focus = f" Focus specifically on: {topic.strip()}." if topic and topic.strip() else ""
    if kind == "summary":
        return (
            "Create a concise, high-yield summary of the provided documents with key takeaways "
            f"and source citations.{focus} Return plain, well-structured text."
        )
    if kind == "study_guide":
        return (
            "Create a structured study guide with core concepts, important definitions, "
            f"and high-yield exam points from the provided documents.{focus} Cite source names where relevant."
        )
    if kind == "flashcards":
        return (
            f"Generate {count} study flashcards strictly from the provided documents.{focus} "
            "Return ONLY a valid JSON array of objects with keys: "
            '"front" (question/prompt), "back" (concise answer), and "source" (source citation). '
            "Do not include markdown code fences or extra text."
        )
    if kind == "mcq":
        return (
            f"Generate {count} multiple-choice questions strictly from the provided documents.{focus} "
            "Return ONLY a valid JSON array of objects with keys: "
            '"question" (string), "options" (array of 4 strings), "answer_index" (integer 0-3), '
            '"explanation" (brief explanation), and "source" (source citation). '
            "Do not include markdown code fences or extra text."
        )
    raise AcademyError(422, f"Unsupported study mode: {kind}")


def _normalize_items(kind: str, raw_items: list) -> list[dict]:
    normalized = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        if kind == "flashcards":
            front = str(item.get("front") or item.get("question") or "").strip()
            back = str(item.get("back") or item.get("answer") or "").strip()
            if front and back:
                normalized.append({
                    "front": front,
                    "back": back,
                    "source": str(item.get("source") or "").strip(),
                })
        elif kind == "mcq":
            question = str(item.get("question") or "").strip()
            raw_opts = item.get("options") or item.get("choices") or []
            if isinstance(raw_opts, dict):
                options = [str(v).strip() for _, v in sorted(raw_opts.items())]
            elif isinstance(raw_opts, list):
                options = [str(o).strip() for o in raw_opts if str(o).strip()]
            else:
                options = []
            if not question or len(options) < 2:
                continue

            ans_raw = item.get("answer_index", item.get("answer", item.get("correct_answer", 0)))
            answer_index = 0
            if isinstance(ans_raw, int) and 0 <= ans_raw < len(options):
                answer_index = ans_raw
            elif isinstance(ans_raw, str):
                s = ans_raw.strip()
                if s.isdigit() and 0 <= int(s) < len(options):
                    answer_index = int(s)
                elif len(s) == 1 and s.upper() in "ABCD":
                    idx = "ABCD".index(s.upper())
                    if idx < len(options):
                        answer_index = idx
                else:
                    for i, opt in enumerate(options):
                        if s.casefold() == opt.casefold():
                            answer_index = i
                            break

            normalized.append({
                "question": question,
                "options": options[:4],
                "answer_index": answer_index,
                "explanation": str(item.get("explanation") or "").strip(),
                "source": str(item.get("source") or "").strip(),
            })
    return normalized


def _extract_json_array(raw_text: str) -> list | None:
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()

    candidates = [cleaned]
    bracket_match = re.search(r"\[[\s\S]*\]", cleaned)
    if bracket_match:
        candidates.append(bracket_match.group(0))

    for candidate in candidates:
        fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
        try:
            parsed = json.loads(fixed)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                for key in ("items", "questions", "mcqs", "flashcards"):
                    if isinstance(parsed.get(key), list):
                        return parsed[key]
        except Exception:
            continue
    return None


def generate_study_item(
    *,
    kind: str,
    document_ids: list[str] | None = None,
    count: int = 5,
    topic: str | None = None,
    mode: str = "auto",
    provider: str | None = None,
    model: str | None = None,
) -> dict:
    if kind not in VALID_KINDS:
        raise AcademyError(422, "Kind must be one of: summary, flashcards, mcq, study_guide.")

    clamped_count = max(1, min(int(count), 15))
    used_ids, source_names, context = _gather_source_context(document_ids)
    prompt = _build_prompt(kind, clamped_count, topic)

    try:
        reply = get_reply(
            prompt,
            mode=mode,
            provider=provider,
            model=model,
            system_context=context,
        )
    except ChatServiceError as exc:
        raise AcademyError(exc.status_code, exc.message) from None

    if kind in {"flashcards", "mcq"}:
        parsed = _extract_json_array(reply.reply)
        if parsed is not None:
            content = {"items": _normalize_items(kind, parsed), "raw": reply.reply}
        else:
            content = {"items": [], "raw": reply.reply}
    else:
        content = {"text": reply.reply}

    label_map = {
        "summary": "Summary",
        "flashcards": "Flashcards",
        "mcq": "MCQ Quiz",
        "study_guide": "Study Guide",
    }
    base_name = source_names[0] if len(source_names) == 1 else f"{source_names[0]} +{len(source_names) - 1}"
    title = f"{label_map[kind]} · {topic.strip()}" if topic and topic.strip() else f"{label_map[kind]} · {base_name}"

    return save_study_item(
        kind=kind,
        title=title,
        document_ids=used_ids,
        source_names=source_names,
        content=content,
        provider=reply.provider,
        model=reply.model,
    )
