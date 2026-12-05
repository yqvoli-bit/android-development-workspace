"""Tests for Phase 13 URL extraction and link summarization context."""
import unittest
from unittest import mock

from backend.app.services.link_reader import build_link_context, extract_urls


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


if __name__ == "__main__":
    unittest.main()
