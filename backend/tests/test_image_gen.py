"""Tests for $0 Cloudflare Workers AI image generation service."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.ai.image_gen import CloudflareImageGenerator, ImageGenError
from backend.app.services.ai import telemetry
from backend.app.services.memory import database


class ImageGenTests(unittest.TestCase):
    def test_unconfigured_raises_503(self):
        gen = CloudflareImageGenerator(account_id="", api_token="")
        self.assertFalse(gen.configured)
        with self.assertRaises(ImageGenError) as ctx:
            gen.generate("A cute cat wearing a stethoscope")
        self.assertEqual(ctx.exception.status_code, 503)

    def test_empty_prompt_raises_400(self):
        gen = CloudflareImageGenerator(account_id="acc123", api_token="tok123")
        with self.assertRaises(ImageGenError) as ctx:
            gen.generate("   ")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_generate_parses_base64_and_clamps_steps(self):
        captured = {}

        def fake_post(url, headers, payload, timeout):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            return {"success": True, "result": {"image": "ZmFrZV9pbWFnZQ=="}}

        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "imggen.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                gen = CloudflareImageGenerator(
                    account_id="acc123",
                    api_token="tok_secret",
                    post=fake_post,
                )
                result = gen.generate("Medical backpack logo", steps=20)

        self.assertEqual(result.provider, "cloudflare")
        self.assertEqual(result.steps, 8)
        self.assertEqual(result.image_base64, "ZmFrZV9pbWFnZQ==")
        self.assertTrue(result.data_uri.startswith("data:image/jpeg;base64,"))
        self.assertIn("/accounts/acc123/ai/run/@cf/black-forest-labs/flux-1-schnell", captured["url"])
        self.assertEqual(captured["headers"]["Authorization"], "Bearer tok_secret")
        self.assertEqual(captured["payload"]["steps"], 8)

    def test_budget_guard_blocks_image_generation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "imggen_budget.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                telemetry.record_usage(
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    input_tokens=10,
                    output_tokens=10,
                    status="ok",
                )
                with mock.patch.dict(os.environ, {"LAILU_DAILY_REQUEST_LIMIT": "1"}):
                    gen = CloudflareImageGenerator(
                        account_id="acc123",
                        api_token="tok_secret",
                        post=lambda u, h, p, t: {"result": {"image": "abc"}},
                    )
                    with self.assertRaises(ImageGenError) as ctx:
                        gen.generate("Test prompt")
                    self.assertEqual(ctx.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()
