"""Fetch and extract readable text or YouTube transcripts from URLs shared in chat."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from xml.etree import ElementTree

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
YOUTUBE_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
MAX_LINK_CHARS = 6000
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
    )
}


def extract_urls(text: str, limit: int = 2) -> list[str]:
    found = URL_RE.findall(text or "")
    cleaned = [u.rstrip(".,);!?") for u in found]
    return list(dict.fromkeys(cleaned))[:limit]


def _fetch_text(url: str, timeout: float = 8.0) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(512 * 1024)
        return raw.decode("utf-8", errors="ignore")


def _fetch_youtube_context(video_id: str, url: str) -> str:
    parts: list[str] = [f"YouTube URL: {url}"]
    try:
        oembed_url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
        meta = json.loads(_fetch_text(oembed_url, timeout=6.0))
        if meta.get("title"):
            parts.append(f"Title: {meta['title']}")
        if meta.get("author_name"):
            parts.append(f"Channel: {meta['author_name']}")
    except Exception:
        pass

    try:
        watch_html = _fetch_text(f"https://www.youtube.com/watch?v={video_id}", timeout=8.0)
        desc_match = re.search(r'"shortDescription":"((?:\\.|[^"\\])*)"', watch_html)
        if desc_match:
            desc = json.loads(f'"{desc_match.group(1)}"')
            if desc.strip():
                parts.append(f"Description: {desc.strip()[:1200]}")

        track_match = re.search(r'"captionTracks":(\[.*?\])', watch_html)
        if track_match:
            tracks = json.loads(track_match.group(1))
            if tracks and isinstance(tracks, list) and tracks[0].get("baseUrl"):
                xml_text = _fetch_text(tracks[0]["baseUrl"], timeout=8.0)
                root = ElementTree.fromstring(xml_text)
                lines = [html.unescape(el.text or "").strip() for el in root.findall(".//text")]
                transcript = " ".join(line for line in lines if line)
                if transcript:
                    parts.append(f"Transcript: {transcript[:MAX_LINK_CHARS]}")
    except Exception:
        pass

    return "\n".join(parts)[:MAX_LINK_CHARS]


def _fetch_webpage_context(url: str) -> str:
    raw_html = _fetch_text(url, timeout=8.0)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.S)
    title = html.unescape(title_match.group(1)).strip() if title_match else ""

    cleaned = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    header = f"Webpage URL: {url}\n" + (f"Title: {title}\n" if title else "")
    return (header + "Content: " + cleaned)[:MAX_LINK_CHARS]


def build_link_context(message: str) -> str | None:
    urls = extract_urls(message)
    if not urls:
        return None
    blocks: list[str] = []
    for url in urls:
        try:
            yt = YOUTUBE_RE.search(url)
            if yt:
                blocks.append(_fetch_youtube_context(yt.group(1), url))
            else:
                blocks.append(_fetch_webpage_context(url))
        except Exception:
            blocks.append(f"Shared URL: {url} (could not fetch page content directly).")
    if not blocks:
        return None
    return (
        "The user shared the following web/video link(s). Summarize or answer based on this extracted content:\n\n"
        + "\n\n---\n\n".join(blocks)
    )
