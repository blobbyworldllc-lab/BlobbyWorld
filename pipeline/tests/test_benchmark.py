"""benchmark.py: duration parsing, title-shape detection and summaries (no network)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

import benchmark  # noqa: E402


class TestParseDuration(unittest.TestCase):
    def test_minutes_and_seconds(self):
        self.assertEqual(benchmark.parse_duration("PT2M15S"), 135)

    def test_hours(self):
        self.assertEqual(benchmark.parse_duration("PT1H2M3S"), 3723)

    def test_garbage_is_zero(self):
        self.assertEqual(benchmark.parse_duration(""), 0)
        self.assertEqual(benchmark.parse_duration("P1D"), 0)


class TestTitleShape(unittest.TestCase):
    def test_instruction_name_matches(self):
        self.assertTrue(benchmark.INSTRUCTION_NAME_TITLE.match(
            "Brush Your Teeth, Flamewelp! Kids Song"))

    def test_plain_description_does_not(self):
        self.assertFalse(benchmark.INSTRUCTION_NAME_TITLE.match(
            "Roomba Race Car Song + Dragon Stunts"))


class TestSummarize(unittest.TestCase):
    def test_summary_has_quartiles_and_shapes(self):
        result = {"query": "q", "videos": [
            {"title": "Brush Your Teeth, Benny! Song", "seconds": 120, "views": 100},
            {"title": "Toothbrush Time", "seconds": 180, "views": 300},
            {"title": "Go to Sleep, Lily! Lullaby", "seconds": 240, "views": 200},
        ]}
        s = benchmark.summarize(result)
        self.assertEqual(s["videos"], 3)
        self.assertEqual(s["length_median_s"], 180)
        self.assertEqual(s["views_median"], 200)
        self.assertEqual(s["views_top"], 300)
        self.assertEqual(s["titles_instruction_name"], 2)

    def test_empty_result(self):
        self.assertEqual(benchmark.summarize({"query": "q", "videos": []})["videos"], 0)


class TestSlug(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(benchmark.slug("Brush your teeth! (kids)"), "brush_your_teeth_kids")


if __name__ == "__main__":
    unittest.main()
