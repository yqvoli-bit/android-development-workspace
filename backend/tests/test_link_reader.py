"""Tests for URL extraction, YouTube caption parsing, and SSRF protection."""
import unittest
from unittest import mock

from backend.app.services.link_reader import (
    _extract_caption_tracks,
    _validate_url,
    build_link_context,
    extract_urls,
)


class LinkReaderTests(unittest.TestCase):
    def test_extract_urls_deduplicates_and_strips_punctuation(self):
        urls = extract_urls("Summarize https://example.com/article. Also https://example.com/article")
        self.assertEqual(urls, ["https://example.com/article"])

    def test_build_link_context_extracts_webpage_title_and_text(self):
        fake_html = "<html><head><title>MBBS Notes</title></head><body><h1>SIADH</h1><p>Hyponatremia.</p></body></html>"
        with mock.patch("backend.app.services.link_reader._fetch_text", return_value=fake_html):
            ctx = build_link_context("Summarize https://example.com/siadh")
        self.assertIsNotNone(ctx)
        self.assertIn("MBBS Notes", ctx)
        self.assertIn("Hyponatremia", ctx)

    def test_extract_caption_tracks_handles_nested_arrays(self):
        fake_watch = (
            'var x = {"captionTracks":[{"baseUrl":"https://www.youtube.com/api/timedtext?v=abc",'
            '"name":{"runs":[{"text":"English"}]}}],"other":[]};'
        )
        tracks = _extract_caption_tracks(fake_watch)
        self.assertEqual(len(tracks), 1)
        self.assertIn("timedtext", tracks[0]["baseUrl"])

    def test_validate_url_blocks_private_and_loopback_hosts(self):
        for bad in (
            "http://127.0.0.1:8000/api/memories",
            "http://localhost:8000/",
            "http://192.168.1.10/admin",
            "http://100.64.0.1:8000/",
            "file:///etc/passwd",
        ):
            with self.assertRaises(ValueError):
                _validate_url(bad, resolve_dns=False)


if __name__ == "__main__":
    unittest.main()
