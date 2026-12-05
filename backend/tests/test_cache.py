"""Tests for privacy-scoped, freshness-aware local SQLite response cache."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.app.services.ai import cache
from backend.app.services.memory import database


class CacheTests(unittest.TestCase):
    def test_freshness_and_privacy_guards(self):
        self.assertTrue(cache.is_cacheable("Explain the mechanism of SIADH"))
        self.assertFalse(cache.is_cacheable("What is the weather today?"))
        self.assertFalse(cache.is_cacheable("Latest news on cardiology"))
        self.assertFalse(cache.is_cacheable("Explain SIADH", is_private=True))
        self.assertFalse(cache.is_cacheable("Explain SIADH", has_history=True))
        self.assertFalse(cache.is_cacheable("Describe this", has_images=True))

    def test_set_get_and_expiration(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "cache.db"
            with mock.patch.object(database, "DATABASE_PATH", db_file):
                key = cache.build_cache_key("Explain SIADH", scope="user1")
                cache.set_cached_response(
                    key,
                    provider="gemini",
                    model="gemini-3.5-flash-lite",
                    reply="SIADH causes hyponatremia.",
                    ttl_seconds=120,
                    now=1000.0,
                )

                hit = cache.get_cached_response(key, now=1050.0)
                self.assertIsNotNone(hit)
                self.assertEqual(hit["reply"], "SIADH causes hyponatremia.")

                expired = cache.get_cached_response(key, now=1200.0)
                self.assertIsNone(expired)

    def test_cache_keys_isolate_scopes(self):
        k1 = cache.build_cache_key("Explain SIADH", scope="user_a")
        k2 = cache.build_cache_key("Explain SIADH", scope="user_b")
        self.assertNotEqual(k1, k2)


if __name__ == "__main__":
    unittest.main()
