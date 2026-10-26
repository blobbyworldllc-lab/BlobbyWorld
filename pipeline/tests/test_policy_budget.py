"""muse_bridge.refresh_for_policy: attempts burned under older QA rules never block a run."""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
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


class TestDeadJobsAreNotResumed(unittest.TestCase):
    NOW = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)

    def rec(self, minutes_ago, account="main"):
        t = self.NOW - timedelta(minutes=minutes_ago)
        return {"job_id": "j", "account": account, "submitted": t.isoformat(timespec="seconds")}

    def test_a_recent_job_on_a_known_account_is_resumed(self):
        self.assertIsNone(muse_bridge.job_is_dead(self.rec(10), 180, {"main"}, self.NOW))

    def test_a_job_on_an_account_that_no_longer_exists_is_dropped(self):
        self.assertIn("not registered", muse_bridge.job_is_dead(self.rec(10, "b"), 180, {"main"}, self.NOW))

    def test_a_job_past_the_timeout_is_dropped_not_given_a_new_timeout(self):
        self.assertIn("past the 180-minute timeout",
                      muse_bridge.job_is_dead(self.rec(200), 180, {"main"}, self.NOW))

    def test_a_record_without_a_readable_time_is_left_alone(self):
        self.assertIsNone(muse_bridge.job_is_dead({"account": "main"}, 180, {"main"}, self.NOW))


class TestReviewFixesReachTheRetake(unittest.TestCase):
    def failed_beat(self):
        return {"status": "episode_review_failed", "planned_prompt": "Viv brushes at the sink.",
                "prompt": "Viv brushes at the sink.", "attempts": 3, "video_file": "old.mp4", "take": 1,
                "snapshot_id": "s", "approved_by": "human", "judged_by": "claude_code",
                "episode_review_fixes": ["Set the scene in the bathroom", "No green puff near Viv"],
                "episode_review_problems": ["location_logic: brushing in bed"]}

    def test_a_failed_shot_regenerates_with_the_reviewers_fixes_in_its_prompt(self):
        beat = self.failed_beat()
        muse_bridge.apply_review_fixes(beat)
        self.assertEqual((beat["status"], beat["attempts"]), ("retry", 0))
        prompt = muse_bridge.job_prompt(beat)
        self.assertIn("Set the scene in the bathroom", prompt)
        self.assertIn("No green puff near Viv", prompt)
        self.assertEqual(beat["planned_prompt"], "Viv brushes at the sink.",
                         "the planned prompt the prompt gate fingerprints is untouched")

    def test_the_old_clip_and_approval_are_dropped(self):
        beat = self.failed_beat()
        muse_bridge.apply_review_fixes(beat)
        for gone in ("video_file", "take", "snapshot_id", "approved_by", "judged_by"):
            self.assertNotIn(gone, beat)
        self.assertEqual(beat["last_review_problems"], ["location_logic: brushing in bed"])

    def test_repeated_fixes_do_not_stack(self):
        beat = self.failed_beat()
        muse_bridge.apply_review_fixes(beat)
        beat.update(status="episode_review_failed", episode_review_fixes=["Set the scene in the bathroom"])
        muse_bridge.apply_review_fixes(beat)
        self.assertEqual(beat["corrections_pending"]["scene"].count("Set the scene in the bathroom"), 1)


if __name__ == "__main__":
    unittest.main()
