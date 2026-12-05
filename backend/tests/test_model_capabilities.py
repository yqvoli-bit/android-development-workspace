import json
import unittest

from backend.app.services.ai.capabilities import (
    TASK_CATEGORIES,
    get_capability_score,
    load_capability_profiles,
)


class ModelCapabilityTests(unittest.TestCase):
    def test_empty_configuration(self):
        self.assertEqual(load_capability_profiles({}), {})

    def test_valid_profiles(self):
        env = {
            "LAILU_MODEL_CAPABILITIES": json.dumps({
                "freemodel": {
                    "claude-haiku-5.5": {
                        "academic": 0.8,
                        "coding": 0.6,
                    }
                }
            })
        }
        profiles = load_capability_profiles(env)

        self.assertEqual(
            profiles[("freemodel", "claude-haiku-5.5")]["academic"],
            0.8,
        )

    def test_scores_are_floats(self):
        env = {
            "LAILU_MODEL_CAPABILITIES": (
                '{"freemodel":{"model-a":{"academic":1}}}'
            )
        }
        profiles = load_capability_profiles(env)
        self.assertEqual(
            profiles[("freemodel", "model-a")]["academic"],
            1.0,
        )

    def test_malformed_json_is_ignored(self):
        self.assertEqual(
            load_capability_profiles({
                "LAILU_MODEL_CAPABILITIES": "{invalid"
            }),
            {},
        )

    def test_non_object_json_is_ignored(self):
        self.assertEqual(
            load_capability_profiles({
                "LAILU_MODEL_CAPABILITIES": "[]"
            }),
            {},
        )

    def test_invalid_scores_are_ignored(self):
        env = {
            "LAILU_MODEL_CAPABILITIES": json.dumps({
                "freemodel": {
                    "model-a": {
                        "academic": 0.8,
                        "coding": 1.5,
                        "medical": -0.1,
                        "research": True,
                        "creative": "high",
                    }
                }
            })
        }
        profiles = load_capability_profiles(env)

        self.assertEqual(
            profiles[("freemodel", "model-a")],
            {"academic": 0.8},
        )

    def test_unknown_categories_are_ignored(self):
        env = {
            "LAILU_MODEL_CAPABILITIES": (
                '{"freemodel":{"model-a":{"unknown":0.9}}}'
            )
        }
        self.assertEqual(load_capability_profiles(env), {})

    def test_unconfigured_model_score_is_unknown(self):
        self.assertIsNone(
            get_capability_score({}, "freemodel", "model-a", "academic")
        )

    def test_missing_task_score_is_unknown(self):
        profiles = {
            ("freemodel", "model-a"): {"academic": 0.8}
        }
        self.assertIsNone(
            get_capability_score(
                profiles, "freemodel", "model-a", "coding"
            )
        )

    def test_known_score_is_returned(self):
        profiles = {
            ("freemodel", "model-a"): {"academic": 0.8}
        }
        self.assertEqual(
            get_capability_score(
                profiles, "freemodel", "model-a", "academic"
            ),
            0.8,
        )

    def test_unknown_task_is_rejected(self):
        self.assertIsNone(
            get_capability_score({}, "freemodel", "model-a", "unknown")
        )

    def test_all_detector_categories_are_supported(self):
        self.assertEqual(
            TASK_CATEGORIES,
            {
                "medical", "academic", "coding", "research",
                "creative", "planning", "general",
            },
        )


if __name__ == "__main__":
    unittest.main()
