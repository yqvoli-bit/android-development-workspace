import unittest

from backend.app.services.ai.task_detector import detect_task


class TaskDetectorTests(unittest.TestCase):

    def test_medical(self):
        self.assertEqual(
            detect_task("Explain the differential diagnosis of this disease").category,
            "medical",
        )

    def test_academic(self):
        self.assertEqual(
            detect_task("Help me prepare for my exam revision").category,
            "academic",
        )

    def test_coding(self):
        self.assertEqual(
            detect_task("Debug this Python function").category,
            "coding",
        )

    def test_research(self):
        self.assertEqual(
            detect_task("Help with research methodology and sample size").category,
            "research",
        )

    def test_creative(self):
        self.assertEqual(
            detect_task("Write a creative story with an interesting character").category,
            "creative",
        )

    def test_planning(self):
        self.assertEqual(
            detect_task("Create a travel itinerary and budget").category,
            "planning",
        )

    def test_general(self):
        self.assertEqual(
            detect_task("Hello, how are you?").category,
            "general",
        )

    def test_empty_message(self):
        result = detect_task("")
        self.assertEqual(result.category, "general")
        self.assertEqual(result.confidence, 0.0)

    def test_ambiguous_message(self):
        result = detect_task("Help me with my work")
        self.assertEqual(result.category, "general")

    def test_multiple_categories(self):
        result = detect_task("Explain Python programming for my exam")
        self.assertEqual(result.category, "general")

    def test_confidence_is_bounded(self):
        result = detect_task("Explain medical diagnosis and treatment")
        self.assertGreaterEqual(result.confidence, 0.0)
        self.assertLessEqual(result.confidence, 1.0)

    def test_reason_is_returned(self):
        result = detect_task("Debug this Python code")
        self.assertTrue(result.reason)

    def test_deterministic(self):
        message = "Explain clinical pharmacology"
        self.assertEqual(detect_task(message), detect_task(message))


if __name__ == "__main__":
    unittest.main()
