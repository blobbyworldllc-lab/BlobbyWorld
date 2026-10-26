"""episode_review.py: the whole-cut continuity gate, with a fake reviewer."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import episode_review as er  # noqa: E402

SCENES = [{"id": i, "location": "Bathroom sink", "characters": ["Viv"], "action": f"a{i}", "end_state": f"e{i}"}
          for i in (1, 2, 3, 4)]


class TestEpisodeReview(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.approved = self.tmp / "approved"
        self.approved.mkdir()
        self.eps = self.tmp / "episodes"
        (self.eps / "ep970").mkdir(parents=True)
        (self.eps / "ep970" / "master_script.json").write_text(json.dumps({"scenes": SCENES}))
        self.clips = []
        for i in (1, 2, 3, 4):
            c = self.tmp / f"c{i}.mp4"
            c.write_bytes(b"x" * i)
            self.clips.append(c)
            (self.approved / f"ep970_beat_{i:02d}.json").write_text(
                json.dumps({"status": "qa_passed", "judged_by": "claude_code", "video_file": str(c)}))

    def _run(self, problems_by_scene, **kw):
        seen = []

        def ask(batch, prev_end, frames):
            seen.append(([int(s["id"]) for s in batch], dict(prev_end)))
            return [{"scene_id": int(s["id"]), "problems": problems_by_scene.get(int(s["id"]), [])}
                    for s in batch if int(s["id"]) in problems_by_scene or not kw.get("skip_unanswered")]
        with mock.patch.object(er.llm, "LAST_VIA", "claude_code"):  # a vision model answered
            r = er.review("ep970", self.approved, self.eps, frames_of=lambda v: [v], ask=ask,
                          only=kw.get("only"))
        return r, seen

    def test_clean_cut_passes_and_unlocks_the_assembler(self):
        r, seen = self._run({})
        self.assertEqual(r["verdict"], "pass")
        self.assertEqual([b for b, _ in seen], [[1, 2, 3], [4]], "scenes go in batches of three")
        self.assertEqual(seen[0][1][2], "e1", "each scene is shown what the previous one ended on")
        er.require_passed("ep970", self.clips, self.eps)

    def test_one_problem_fails_the_scene_and_flags_its_record_with_the_fix(self):
        bad = {"type": "location_logic", "what": "brushing in bed", "fix": "Viv brushes at the bathroom sink"}
        r, _ = self._run({3: [bad]})
        self.assertEqual((r["verdict"], r["failed_scenes"]), ("fail", [3]))
        rec = json.loads((self.approved / "ep970_beat_03.json").read_text())
        self.assertEqual(rec["status"], er.FAILED_STATUS)
        self.assertEqual(rec["episode_review_fixes"], ["Viv brushes at the bathroom sink"])
        self.assertEqual(json.loads((self.approved / "ep970_beat_02.json").read_text())["status"], "qa_passed")
        with self.assertRaises(er.EpisodeReviewBlocked) as cm:
            er.require_passed("ep970", self.clips, self.eps)
        self.assertIn("brushing in bed", str(cm.exception))

    def test_a_scene_the_reviewer_skipped_counts_as_failed(self):
        r, _ = self._run({1: [], 2: []}, skip_unanswered=True)
        self.assertEqual(r["failed_scenes"], [3, 4])

    def test_no_review_or_a_changed_clip_blocks(self):
        with self.assertRaises(er.EpisodeReviewBlocked):
            er.require_passed("ep970", self.clips, self.eps)
        self._run({})
        self.clips[0].write_bytes(b"regenerated clip")
        with self.assertRaises(er.EpisodeReviewBlocked) as cm:
            er.require_passed("ep970", self.clips, self.eps)
        self.assertIn("OUT OF DATE", str(cm.exception))

    def test_rechecking_a_few_scenes_keeps_the_other_answers(self):
        bad = {"type": "identity", "what": "ponytail", "fix": "short hair"}
        self._run({2: [bad]})
        with self.assertRaises(Exception):  # flagged: the review cannot re-run until the shot is regenerated
            self._run({2: []}, only=[2])
        (self.approved / "ep970_beat_02.json").write_text(
            json.dumps({"status": "qa_passed", "judged_by": "claude_code", "video_file": str(self.clips[1])}))
        r, _ = self._run({2: []}, only=[2])
        self.assertEqual(r["verdict"], "pass")
        r2, _ = self._run({}, only=[1])
        self.assertEqual(r2["verdict"], "pass")

    def test_a_pass_nobody_earned_is_not_proof(self):
        # ep007: the master was assembled on an episode_review.json that said "pass" with zero scenes
        # reviewed and no judge, and shipped gas-looking effects and brushing in bed.
        self._run({})
        f = self.eps / "ep970" / "episode_review.json"
        good = json.loads(f.read_text())
        for tamper in ({"judged_by": None}, {"judged_by": "chatgpt"}, {"answered_scenes": []},
                       {"answered_scenes": [1, 2, 3]}):
            f.write_text(json.dumps({**good, **tamper}))
            with self.assertRaises(er.EpisodeReviewBlocked) as cm:
                er.require_passed("ep970", self.clips, self.eps)
            self.assertIn("NOT PROOF", str(cm.exception), tamper)
        f.write_text(json.dumps(good))
        er.require_passed("ep970", self.clips, self.eps)

    def test_the_checklist_names_the_mistakes_that_got_through_on_ep007(self):
        text = er.CHECKLIST.lower()
        for word in ("ponytail", "green gas", "bathroom sink", "own brush", "lying down", "two vivs"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
