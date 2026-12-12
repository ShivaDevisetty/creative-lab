import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_humanizer  # noqa: E402
import writing_patterns as wp  # noqa: E402


class PreservationTests(unittest.TestCase):
    def test_dev_split_blocks_faulty_rewrites_and_passes_safe_ones(self):
        report = eval_humanizer.evaluate("dev")
        self.assertEqual(report["safe_falsely_blocked"], 0, report["false_blocks"])
        self.assertGreaterEqual(report["recall"], .95, report["misses"])

    def test_reformatting_is_not_a_fact_change(self):
        self.assertTrue(wp.compare("Reviewed on 14 May 2025 with 40,000 images.", "Reviewed on May 14, 2025 with 40000 images.")["safe"])
        self.assertTrue(wp.compare("About 80 percent watch muted.", "About eighty percent watch muted.")["safe"])
        self.assertTrue(wp.compare("It's not merely decoration but a way to guide the eye.", "It guides the eye.")["safe"])

    def test_corruptions_are_blocked(self):
        for before, after in [("Exports are 1080 x 1920.", "Exports are 1080 x 192:0."),
                              ("Research shows that 80 percent watch muted.", "Eighty percent watch muted."),
                              ("Run pip install vite==5.2.0 first.", "Run pip install vite first."),
                              ("Caching may help.", "Caching will help."),
                              ("The API does not store tokens.", "The API does store tokens.")]:
            self.assertFalse(wp.compare(before, after)["safe"], after)

    def test_clean_text_is_not_sent_to_the_model(self):
        def chat(*args, **kwargs):
            raise AssertionError("model must not be called")
        result = wp.humanize(chat, "m", "Run npm install vite before 9 am.", config=None, project=None)
        self.assertTrue(result["unchanged"])
        self.assertEqual(result["text"], "Run npm install vite before 9 am.")


if __name__ == "__main__":
    unittest.main()
