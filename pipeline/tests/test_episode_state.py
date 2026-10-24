"""Tests for episode_state.py (resume-after-crash bookkeeping)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from episode_state import STAGES, EpisodeState  # noqa: E402


class TestEpisodeState(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ep_state_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _state(self):
        return EpisodeState("ep999", self.tmp)

    def test_new_episode_all_pending(self):
        s = self._state()
        self.assertEqual(s.next_stage(), STAGES[0])
        self.assertTrue(all(s.status(n) == "pending" for n in STAGES))

    def test_success_marks_done_and_persists(self):
        self.assertEqual(STAGES[:2], ["outline", "script"], "the story is planned before the screenplay")
        for name in ("outline", "script"):
            with self._state().stage(name, note="idea"):
                pass
        s = self._state()  # reload from disk
        self.assertTrue(s.is_done("script"))
        self.assertEqual(s.data["stages"]["script"]["note"], "idea")
        self.assertEqual(s.next_stage(), "script_review")

    def test_exception_marks_failed_and_reraises(self):
        s = self._state()
        with self.assertRaises(RuntimeError):
            with s.stage("assemble"):
                raise RuntimeError("scene_005 crashed")
        s = self._state()
        self.assertEqual(s.status("assemble"), "failed")
        self.assertIn("scene_005 crashed", s.data["stages"]["assemble"]["error"])

    def test_retry_after_failure_clears_error(self):
        s = self._state()
        with self.assertRaises(RuntimeError):
            with s.stage("assemble"):
                raise RuntimeError("boom")
        with s.stage("assemble"):
            pass
        self.assertNotIn("error", self._state().data["stages"]["assemble"])

    def test_interrupted_stage_is_not_done(self):
        s = self._state()
        s.mark("generate", "running")  # process killed here
        self.assertFalse(self._state().is_done("generate"))

    def test_reset_clears_stage_and_later(self):
        s = self._state()
        for n in STAGES:
            s.mark(n, "done")
        s.reset("clip_qa")
        s = self._state()
        self.assertTrue(s.is_done("generate"))
        self.assertEqual(s.next_stage(), "clip_qa")
        self.assertEqual(s.status("publish"), "pending")

    def test_unknown_stage_or_status_rejected(self):
        s = self._state()
        with self.assertRaises(KeyError):
            s.mark("upload_to_tiktok", "done")
        with self.assertRaises(ValueError):
            s.mark("script", "kinda_done")

    def test_file_is_valid_json(self):
        self._state().mark("script", "done")
        json.loads((self.tmp / "ep999" / "state.json").read_text())


if __name__ == "__main__":
    unittest.main()
