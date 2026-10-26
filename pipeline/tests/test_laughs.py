"""laughs.py: the laugh rating, checked by code from the editor's laugh_map."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import laughs  # noqa: E402

SCRIPT = {"scenes": [{"id": i} for i in range(1, 11)]}


def lm(levels, gags=None):
    gags = gags or ["slapstick", "silly_sound", "surprise", "reaction", "callback"] * 2
    return [{"scene_id": i, "laugh": lv, "gag": gags[i - 1] if lv else "none"} for i, lv in enumerate(levels, 1)]


class TestLaughs(unittest.TestCase):
    def test_a_funny_varied_episode_with_a_late_peak_and_a_callback_scores_ten(self):
        r = laughs.rate(lm([2, 2, 2, 2, 2, 2, 2, 2, 3, 2]), SCRIPT)
        self.assertEqual((r["score"], r["problems"]), (10, []))

    def test_a_flat_stretch_costs_points_and_says_where(self):
        r = laughs.rate(lm([2, 0, 1, 0, 1, 2, 2, 2, 3, 2]), SCRIPT)
        self.assertTrue(any("no giggle" in p for p in r["problems"]), r["problems"])
        self.assertLess(r["score"], 10)

    def test_one_joke_repeated_is_not_variety(self):
        r = laughs.rate(lm([2] * 10, ["slapstick"] * 10), SCRIPT)
        self.assertTrue(any("kind(s) of gag" in p for p in r["problems"]))
        self.assertTrue(any("no callback" in p for p in r["problems"]))

    def test_the_peak_must_come_late(self):
        r = laughs.rate(lm([3, 2, 2, 2, 2, 2, 2, 2, 2, 2]), SCRIPT)
        self.assertTrue(any("belly laugh" in p for p in r["problems"]))

    def test_a_missing_label_fails_the_rule_instead_of_passing(self):
        r = laughs.rate(lm([2, 2, 2, 2, 2, 2, 2, 2, 3, 2])[:-3], SCRIPT)
        self.assertTrue(any("missing scene(s) [8, 9, 10]" in p for p in r["problems"]))
        self.assertLessEqual(laughs.rate(None, SCRIPT)["score"], 4)

    def test_the_editor_is_asked_for_it_on_scripts_only(self):
        import story_review as sr
        self.assertIn("laugh_map", sr.build_prompt({"scenes": []}, "script"))
        self.assertNotIn("laugh_map", sr.build_prompt({"beats": []}, "outline").split("SCRIPT:")[0])

    def test_a_low_laugh_rating_fails_the_story_review_with_notes(self):
        import story_review as sr
        script = {"scenes": [{"id": i} for i in range(1, 7)], "title": "t"}
        flat = {"scores": {k: 8 for k in sr.CRITERIA}, "scene_notes": [], "overall_notes": [], "strongest_moment": "x",
                "laugh_map": [{"scene_id": i, "laugh": 1, "gag": "reaction"} for i in range(1, 7)]}
        out = sr.review(script, ask=lambda p, s, **k: flat)
        self.assertEqual(out["verdict"], "fail")
        self.assertIn("laughs", out["weak"])
        self.assertTrue(any(n.startswith("Laughs:") for n in out["overall_notes"]))


    def test_changing_the_laugh_rules_invalidates_saved_reviews(self):
        import story_review as sr
        before = sr.editor_version()
        original = laughs.ASK
        try:
            laughs.ASK = original + " (changed)"
            self.assertNotEqual(sr.editor_version(), before)
        finally:
            laughs.ASK = original
        self.assertEqual(sr.editor_version(), before)


if __name__ == "__main__":
    unittest.main()
