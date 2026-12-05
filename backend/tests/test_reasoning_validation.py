import unittest

from backend.app.services.ai.reasoning import (
    TASK_INSTRUCTIONS,
    build_system_context,
)
from backend.app.services.ai.response_validation import (
    MAX_RESPONSE_CHARS,
    validate_response,
)


class ReasoningContextTests(unittest.TestCase):
    def test_all_task_categories_have_guidance(self):
        expected = {
            "medical", "academic", "coding", "research",
            "creative", "planning", "general",
        }
        self.assertEqual(set(TASK_INSTRUCTIONS), expected)

    def test_each_category_builds_nonempty_context(self):
        for category in TASK_INSTRUCTIONS:
            with self.subTest(category=category):
                context = build_system_context(category)
                self.assertTrue(context.strip())
                self.assertIn(TASK_INSTRUCTIONS[category], context)

    def test_unknown_category_uses_general_guidance(self):
        context = build_system_context("unknown-category")
        self.assertIn(TASK_INSTRUCTIONS["general"], context)

    def test_existing_memory_context_is_preserved(self):
        memory = '{"category":"project","content":"Lailu"}'
        context = build_system_context("coding", memory)
        self.assertIn(TASK_INSTRUCTIONS["coding"], context)
        self.assertIn(memory, context)
        self.assertIn("reference data", context)

    def test_empty_memory_context_is_not_added(self):
        context = build_system_context("general", "   ")
        self.assertNotIn("Additional saved context follows", context)


class ResponseValidationTests(unittest.TestCase):
    def test_valid_text_is_trimmed(self):
        self.assertEqual(validate_response("  Hello.  "), "Hello.")

    def test_non_string_is_rejected(self):
        for value in (None, 123, [], {}):
            with self.subTest(value=value):
                self.assertIsNone(validate_response(value))

    def test_blank_text_is_rejected(self):
        self.assertIsNone(validate_response(""))
        self.assertIsNone(validate_response("   \n\t"))

    def test_oversized_text_is_rejected(self):
        self.assertIsNone(validate_response("x" * (MAX_RESPONSE_CHARS + 1)))

    def test_null_character_is_rejected(self):
        self.assertIsNone(validate_response("Hello\x00world"))


if __name__ == "__main__":
    unittest.main()
