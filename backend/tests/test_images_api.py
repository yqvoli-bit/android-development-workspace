"""Image generation route tests. No network calls."""
import unittest
from unittest import mock

from fastapi import HTTPException

from backend.app.routes import images as image_routes
from backend.app.services.ai.image_gen import GeneratedImage, ImageGenError


def _fake_image(prompt: str) -> GeneratedImage:
    return GeneratedImage(
        provider="cloudflare",
        model="flux",
        prompt=prompt,
        image_base64="abc",
        data_uri="data:image/jpeg;base64,abc",
        steps=4,
    )


class ImageRouteTests(unittest.TestCase):
    def test_generate_returns_data_uri(self):
        factory = mock.Mock()
        factory.return_value.generate.return_value = _fake_image("a cat")

        with mock.patch.object(image_routes, "CloudflareImageGenerator", factory):
            result = image_routes.generate_image(image_routes.ImageRequest(prompt="a cat"))

        self.assertEqual(result["image"], "data:image/jpeg;base64,abc")
        self.assertEqual(result["provider"], "cloudflare")
        self.assertEqual(result["prompt"], "a cat")

    def test_generate_maps_safe_errors(self):
        factory = mock.Mock()
        factory.return_value.generate.side_effect = ImageGenError(503, "not configured")

        with mock.patch.object(image_routes, "CloudflareImageGenerator", factory):
            with self.assertRaises(HTTPException) as ctx:
                image_routes.generate_image(image_routes.ImageRequest(prompt="a cat"))

        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(ctx.exception.detail, "not configured")

    def test_status_reports_configuration(self):
        factory = mock.Mock()
        factory.return_value = mock.Mock(
            configured=True, provider_id="cloudflare", model="flux"
        )

        with mock.patch.object(image_routes, "CloudflareImageGenerator", factory):
            status = image_routes.image_status()

        self.assertTrue(status["configured"])
        self.assertEqual(status["provider"], "cloudflare")


if __name__ == "__main__":
    unittest.main()
