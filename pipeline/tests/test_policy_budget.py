"""muse_bridge.refresh_for_policy: attempts burned under older QA rules never block a run."""

import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import muse_bridge  # noqa: E402


class TestRefreshForPolicy(unittest.TestCase):
    def test_a_stuck_shot_gets_a_fresh_budget_once_per_policy(self):
        beat = {"status": "qa_failed_final", "attempts": 4, "qa_error": "stale", "qa_issues": ["x"]}
        self.assertTrue(muse_bridge.refresh_for_policy(beat, 2))
        self.assertEqual((beat["status"], beat["attempts"], beat["qa_policy"]), ("retry", 0, 2))
        self.assertNotIn("qa_error", beat)
        beat["attempts"] = 2  # attempts under the current policy are kept
        self.assertFalse(muse_bridge.refresh_for_policy(beat, 2))
        self.assertEqual(beat["attempts"], 2)

    def test_a_new_policy_version_resets_again(self):
        beat = {"status": "retry", "attempts": 3, "qa_policy": 2}
        self.assertTrue(muse_bridge.refresh_for_policy(beat, 3))
        self.assertEqual(beat["attempts"], 0)

    def test_a_passed_shot_is_never_touched(self):
        beat = {"status": "qa_passed", "attempts": 1, "judged_by": "claude_code"}
        self.assertFalse(muse_bridge.refresh_for_policy(beat, 2))
        self.assertEqual(beat["status"], "qa_passed")

    def test_the_live_config_carries_a_policy_version(self):
        cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
        self.assertIsNotNone(cfg["qa"].get("policy_version"))


if __name__ == "__main__":
    unittest.main()
