"""run_pipeline --compile builds through assemble_episode and fails closed."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import assemble_episode  # noqa: E402
import run_pipeline  # noqa: E402
from clip_gate import QAGateBlocked  # noqa: E402


class TestCompileFailsClosed(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="compile_"))
        self.approved = self.tmp / "queue" / "approved"
        self.approved.mkdir(parents=True)
        ep = self.tmp / "episodes" / "ep999"
        ep.mkdir(parents=True)
        (ep / "master_script.json").write_text(json.dumps({"scenes": [{"id": 1}, {"id": 2}]}))
        self.clip = self.tmp / "clip.mp4"
        self.clip.write_bytes(b"x")
        for p in (mock.patch.object(run_pipeline, "APPROVED", self.approved),
                  mock.patch.object(run_pipeline, "BASE", self.tmp)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _beat(self, n, **fields):
        (self.approved / f"ep999_beat_{n:02d}.json").write_text(json.dumps(fields))

    def test_partial_qa_blocks_before_any_ffmpeg(self):
        self._beat(1, status="qa_passed", video_file=str(self.clip))
        self._beat(2, status="approved")
        with mock.patch.object(assemble_episode.subprocess, "run") as ff:
            with self.assertRaises(QAGateBlocked):
                run_pipeline.stage_compile("ep999")
            ff.assert_not_called()

    def test_delegates_to_episode_assembler(self):
        with mock.patch.object(assemble_episode, "assemble", return_value=Path("out.mp4")) as a:
            self.assertEqual(run_pipeline.stage_compile("ep999"), Path("out.mp4"))
        a.assert_called_once_with("ep999", self.approved, self.tmp / "episodes")

    def test_failed_cut_review_stops_the_stage(self):
        err = assemble_episode.CutReviewFailed("Cut review FAILED: dead air at 12.0s")
        with mock.patch.object(assemble_episode, "assemble", side_effect=err):
            with self.assertRaises(SystemExit) as cm:
                run_pipeline.stage_compile("ep999")
        self.assertIn("dead air", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
