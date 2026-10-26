"""speed_budget.py: a runaway loop of model calls stops the run instead of quietly burning minutes."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import speed_budget as sb  # noqa: E402
import world_model  # noqa: E402


class TestSpeedBudget(unittest.TestCase):
    def test_calls_are_classified_by_their_prompt(self):
        self.assertEqual(sb.kind_of("Read this children's cartoon screenplay and write down"), "read_screenplay")
        self.assertEqual(sb.kind_of("For a children's cartoon, describe the everyday activity 'x'"), "draft_card")
        self.assertEqual(sb.kind_of("Revise the master script for episode"), "rewrite_script")
        self.assertEqual(sb.kind_of("something new"), "other")

    def test_a_runaway_loop_stops_with_a_message_naming_it(self):
        cap = sb.limits()["calls_per_run"]["draft_card"]
        for _ in range(cap):
            sb.note("describe the everyday activity 'a'", 6.0)
        with self.assertRaises(sb.SpeedBudgetExceeded) as cm:
            sb.note("describe the everyday activity 'b'", 6.0)
        self.assertIn("draft_card", str(cm.exception))
        self.assertIn("fix the loop", str(cm.exception))

    def test_unknown_kinds_get_the_default_cap(self):
        cap = sb.limits()["calls_per_run"]["default"]
        for _ in range(cap):
            sb.note("a brand new per-item loop", 1.0)
        with self.assertRaises(sb.SpeedBudgetExceeded):
            sb.note("a brand new per-item loop", 1.0)

    def test_total_model_time_has_a_cap_and_the_message_shows_where_it_went(self):
        with self.assertRaises(sb.SpeedBudgetExceeded) as cm:
            sb.note("Read this children's cartoon screenplay", sb.limits()["total_seconds_per_run"] + 1)
        self.assertIn("read_screenplay 1x", str(cm.exception))

    def test_it_does_not_look_like_the_errors_callers_fall_back_on(self):
        self.assertFalse(issubclass(sb.SpeedBudgetExceeded, RuntimeError))

    def test_designed_loops_stay_under_their_caps(self):
        self.assertLessEqual(world_model.MAX_NEW_CARDS, sb.limits()["calls_per_run"]["draft_card"])

    def test_the_real_ep007_overrun_would_have_been_stopped(self):
        # 40 card drafts in one run
        with self.assertRaises(sb.SpeedBudgetExceeded):
            for _ in range(40):
                sb.note("describe the everyday activity 'sneezing'", 6.7)


if __name__ == "__main__":
    unittest.main()
