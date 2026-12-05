"""Safe file validation, multi-format text extraction, media storage, and chunking."""
from __future__ import annotations

import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

TEXT_EXTENSIONS = frozenset({".txt", ".md", ".csv", ".json"})
DOC_EXTENSIONS = frozenset({".pdf", ".docx"})
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm", ".mkv"})
AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".ogg"})

ALLOWED_EXTENSIONS = (
    TEXT_EXTENSIONS | DOC_EXTENSIONS | IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS
)

MAX_UPLOAD_BYTES = 250 * 1024 * 1024  # 250 MB per file for large MBBS textbooks
CHUNK_TARGET_CHARS = 900
CHUNK_OVERLAP_CHARS = 120

PROJECT_ROOT = Path(__file__).resolve().parents[4]
UPLOADS_DIR = PROJECT_ROOT / "data" / "uploads"


class DocumentExtractionError(Exception):
    """Raised when an uploaded document is invalid, unsupported, or unreadable."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ExtractedSegment:
    text: str
    page_number: int | None = None
    section_label: str | None = None


@dataclass(frozen=True)
class DocumentChunk:
    chunk_index: int
    page_number: int | None
    section_label: str | None
    content: str


def sanitize_filename(raw_name: str | None) -> str:
    """Strip directory paths and control characters from an uploaded filename."""
    if not raw_name or not raw_name.strip():
        raise DocumentExtractionError(400, "Filename is required.")
    base = Path(raw_name.replace("\\", "/")).name.strip()
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise DocumentExtractionError(400, "Invalid filename.")
    return cleaned[:200]


def validate_upload(filename: str, data: bytes) -> str:
    """Return normalized file extension if filename and size are valid."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentExtractionError(
            415,
            "Unsupported file type. Upload PDF, DOCX, TXT, MD, CSV, JSON, images, audio, or video files.",
        )
    if not data:
        raise DocumentExtractionError(400, "Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise DocumentExtractionError(
            413,
            f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
        )
    return ext


def extract_segments(filename: str, data: bytes) -> tuple[list[ExtractedSegment], int]:
    """Extract ordered text segments and page count from supported formats."""
    safe_name = sanitize_filename(filename)
    ext = validate_upload(safe_name, data)

    if ext in TEXT_EXTENSIONS:
        return _extract_plain_text(data, is_markdown=(ext == ".md"))
    if ext == ".pdf":
        return _extract_pdf(data)
    if ext == ".docx":
        return _extract_docx(data)
    if ext in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS:
        return _store_media_file(safe_name, ext, data)
    raise DocumentExtractionError(415, "Unsupported file type.")


def _store_media_file(filename: str, ext: str, data: bytes) -> tuple[list[ExtractedSegment], int]:
    """Persist image/video/audio file locally and create a searchable metadata segment."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:12]}_{filename}"
    dest = UPLOADS_DIR / stored_name
    dest.write_bytes(data)

    if ext in IMAGE_EXTENSIONS:
        kind = "Image"
    elif ext in VIDEO_EXTENSIONS:
        kind = "Video"
    else:
        kind = "Audio"

    size_kb = max(1, round(len(data) / 1024))
    summary = (
        f"{kind} attachment: {filename} ({ext.lstrip('.').upper()}, {size_kb} KB). "
        f"Saved locally at data/uploads/{stored_name}."
    )
    return [ExtractedSegment(text=summary, page_number=1, section_label=f"{kind} Attachment")], 1


def _extract_plain_text(data: bytes, *, is_markdown: bool) -> tuple[list[ExtractedSegment], int]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except UnicodeDecodeError:
            raise DocumentExtractionError(400, "Could not decode text file.") from None

    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        raise DocumentExtractionError(400, "No readable text found in the uploaded file.")

    if not is_markdown:
        return [ExtractedSegment(text=normalized, page_number=1, section_label=None)], 1

    segments: list[ExtractedSegment] = []
    current_heading: str | None = None
    buffer: list[str] = []

    for line in normalized.splitlines():
        heading_match = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
        if heading_match:
            if buffer and "\n".join(buffer).strip():
                segments.append(
                    ExtractedSegment(
                        text="\n".join(buffer).strip(),
                        page_number=1,
                        section_label=current_heading,
                    )
                )
                buffer = []
            current_heading = heading_match.group(2).strip()[:120]
        else:
            buffer.append(line)

    if buffer and "\n".join(buffer).strip():
        segments.append(
            ExtractedSegment(
                text="\n".join(buffer).strip(),
                page_number=1,
                section_label=current_heading,
            )
        )

    if not segments:
        segments.append(ExtractedSegment(text=normalized, page_number=1, section_label=current_heading))
    return segments, 1


def _extract_pdf(data: bytes) -> tuple[list[ExtractedSegment], int]:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        raise DocumentExtractionError(400, "Could not read PDF file. It may be corrupted or encrypted.") from None

    if getattr(reader, "is_encrypted", False):
        raise DocumentExtractionError(400, "Encrypted PDFs are not supported. Upload an unlocked PDF.")

    page_count = len(reader.pages)
    if page_count == 0:
        raise DocumentExtractionError(400, "PDF contains no pages.")

    segments: list[ExtractedSegment] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            page_text = (page.extract_text() or "").strip()
        except Exception:
            page_text = ""
        if page_text:
            segments.append(
                ExtractedSegment(
                    text=page_text,
                    page_number=idx,
                    section_label=f"Page {idx}",
                )
            )

    if not segments:
        raise DocumentExtractionError(
            400,
            "No extractable text found in PDF (scanned image-only PDFs are not supported yet).",
        )
    return segments, page_count


def _extract_docx(data: bytes) -> tuple[list[ExtractedSegment], int]:
    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception:
        raise DocumentExtractionError(400, "Could not read DOCX file.") from None

    segments: list[ExtractedSegment] = []
    current_heading: str | None = None
    buffer: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        if style_name.lower().startswith("heading"):
            if buffer:
                segments.append(
                    ExtractedSegment(
                        text="\n".join(buffer).strip(),
                        page_number=1,
                        section_label=current_heading,
                    )
                )
                buffer = []
            current_heading = text[:120]
        else:
            buffer.append(text)

    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            buffer.append("\n".join(rows))

    if buffer:
        segments.append(
            ExtractedSegment(
                text="\n".join(buffer).strip(),
                page_number=1,
                section_label=current_heading,
            )
        )

    if not segments:
        raise DocumentExtractionError(400, "No readable text found in DOCX file.")
    return segments, 1


def chunk_segments(
    segments: list[ExtractedSegment],
    *,
    target_chars: int = CHUNK_TARGET_CHARS,
    overlap_chars: int = CHUNK_OVERLAP_CHARS,
) -> list[DocumentChunk]:
    """Split extracted segments into overlapping retrieval chunks preserving source metadata."""
    chunks: list[DocumentChunk] = []
    chunk_index = 0

    for seg in segments:
        cleaned = re.sub(r"\n{3,}", "\n\n", seg.text).strip()
        if not cleaned:
            continue
        if len(cleaned) <= target_chars:
            chunks.append(
                DocumentChunk(
                    chunk_index=chunk_index,
                    page_number=seg.page_number,
                    section_label=seg.section_label,
                    content=cleaned,
                )
            )
            chunk_index += 1
            continue

        start = 0
        step = max(1, target_chars - overlap_chars)
        while start < len(cleaned):
            end = min(len(cleaned), start + target_chars)
            if end < len(cleaned):
                split_at = cleaned.rfind(" ", start + step // 2, end)
                if split_at > start:
                    end = split_at
            piece = cleaned[start:end].strip()
            if piece:
                chunks.append(
                    DocumentChunk(
                        chunk_index=chunk_index,
                        page_number=seg.page_number,
                        section_label=seg.section_label,
                        content=piece,
                    )
                )
                chunk_index += 1
            if end >= len(cleaned):
                break
            start = max(start + 1, end - overlap_chars)

    return chunks
