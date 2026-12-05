import json
import unittest
from unittest.mock import patch

from backend.app.services.memory import retrieval


class MemoryRetrievalTests(unittest.TestCase):

    @patch.object(retrieval, "search_memories")
    def test_unconfirmed_memories_are_excluded(self, mock_search):
        mock_search.return_value = [
            {
                "id": "1",
                "category": "project",
                "content": "Lailu assistant project",
                "is_confirmed": True,
            },
            {
                "id": "2",
                "category": "personal",
                "content": "Lailu private information",
                "is_confirmed": False,
            },
        ]

        results = retrieval.retrieve_relevant_memories("Lailu project")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["content"], "Lailu assistant project")

    def test_memory_context_uses_valid_json(self):
        memories = [
            {
                "category": "project",
                "content": 'Lailu says "hello" and \\ remembers.',
            }
        ]

        context = retrieval.build_memory_context(memories)
        record = context.split("\n\n", 1)[1]
        parsed = json.loads(record)

        self.assertEqual(parsed["content"], memories[0]["content"])

    def test_memory_context_is_bounded(self):
        memories = [
            {
                "category": "project",
                "content": "A" * 10000,
            }
        ]

        context = retrieval.build_memory_context(memories)

        self.assertIsNotNone(context)
        records = context.split("\n\n", 1)[1]
        self.assertLessEqual(len(records), retrieval.MAX_CONTEXT_CHARS)

    @patch.object(retrieval, "search_memories")
    def test_more_relevant_memory_ranks_first(self, mock_search):
        def search_side_effect(word):
            if word == "lailu":
                return [
                    {
                        "id": "1",
                        "category": "project",
                        "content": "Lailu",
                        "is_confirmed": True,
                        "is_pinned": 1,
                    },
                    {
                        "id": "2",
                        "category": "project",
                        "content": "Lailu assistant project",
                        "is_confirmed": True,
                        "is_pinned": 0,
                    },
                ]

            if word == "assistant":
                return [
                    {
                        "id": "2",
                        "category": "project",
                        "content": "Lailu assistant project",
                        "is_confirmed": True,
                        "is_pinned": 0,
                    }
                ]

            return []

        mock_search.side_effect = search_side_effect

        results = retrieval.retrieve_relevant_memories(
            "Lailu assistant",
            limit=2,
        )

        self.assertEqual(results[0]["content"], "Lailu assistant project")


if __name__ == "__main__":
    unittest.main()
