"""Tests for Phase 10 Gemini Vision inline image payloads."""
import unittest

from backend.app.services.ai.gemini import GeminiProvider


class GeminiVisionTests(unittest.TestCase):
    def test_build_request_includes_inline_image_parts(self):
        provider = GeminiProvider(
            api_key="test-key",
            models=("gemini-3.5-flash-lite",),
            timeout=30.0,
            max_tokens=1024,
        )
        _, _, payload = provider.build_request(
            "Explain this ECG strip",
            "gemini-3.5-flash-lite",
            images=[{"mime_type": "image/png", "data": "ZmFrZWltYWdl"}],
        )
        parts = payload["contents"][0]["parts"]
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0]["text"], "Explain this ECG strip")
        self.assertEqual(parts[1]["inlineData"]["mimeType"], "image/png")
        self.assertEqual(parts[1]["inlineData"]["data"], "ZmFrZWltYWdl")


if __name__ == "__main__":
    unittest.main()
