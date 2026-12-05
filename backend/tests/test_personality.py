"""Tests for Lailu's core personality system prompt."""
import os
import unittest
from unittest import mock

from backend.app.core.personality import DEFAULT_SYSTEM_PROMPT, get_system_prompt


class PersonalityPromptTests(unittest.TestCase):
    def test_returns_default_prompt_when_env_unset(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LAILU_SYSTEM_PROMPT", None)
            prompt = get_system_prompt()
            self.assertEqual(prompt, DEFAULT_SYSTEM_PROMPT)
            self.assertIn("Lailu", prompt)

    def test_env_override_replaces_default_prompt(self):
        with mock.patch.dict(os.environ, {"LAILU_SYSTEM_PROMPT": "You are Lailu, concise study buddy."}):
            self.assertEqual(get_system_prompt(), "You are Lailu, concise study buddy.")


if __name__ == "__main__":
    unittest.main()
