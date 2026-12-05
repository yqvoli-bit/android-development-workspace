"""Tests for local token-aware context compaction."""
import unittest

from backend.app.services.ai.context_manager import compact_history


class ContextManagerTests(unittest.TestCase):
    def test_short_history_is_not_compacted(self):
        history = [
            {"role": "user", "content": "What is SIADH?"},
            {"role": "assistant", "content": "Syndrome of inappropriate antidiuretic hormone secretion."},
        ]
        compacted, changed = compact_history(
            history, message="How is it treated?", max_tokens=2000
        )
        self.assertFalse(changed)
        self.assertEqual(len(compacted), 2)

    def test_long_history_is_compacted_and_keeps_recent_turns(self):
        history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i}: " + ("clinical note " * 60)}
            for i in range(10)
        ]
        compacted, changed = compact_history(
            history, message="Summarize the last point", max_tokens=800, keep_recent=2
        )
        self.assertTrue(changed)
        self.assertLess(len(compacted), len(history))
        self.assertIn("Earlier conversation summary:", compacted[0]["content"])
        self.assertTrue(any("Turn 9:" in t["content"] for t in compacted))

    def test_empty_history_returns_empty(self):
        compacted, changed = compact_history([], message="Hello")
        self.assertEqual(compacted, [])
        self.assertFalse(changed)


if __name__ == "__main__":
    unittest.main()
