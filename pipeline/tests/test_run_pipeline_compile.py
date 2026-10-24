"""run_pipeline.stage_compile must refuse to build an episode with any beat
that has not passed QA (it used to silently compile the passed subset)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import run_pipeline  # noqa: E402
from clip_gate import QAGateBlocked  # noqa: E402


class TestCompileFailsClosed(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="compile_"))
        self.approved = self.tmp / "queue" / "approved"
        self.approved.mkdir(parents=True)
        (self.tmp / "episodes" / "ep999").mkdir(parents=True)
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

    def test_partial_qa_blocks_and_never_calls_ffmpeg(self):
        self._beat(1, status="qa_passed", video_file=str(self.clip))
        self._beat(2, status="approved")
        with mock.patch.object(run_pipeline.subprocess, "run") as ff:
            with self.assertRaises(QAGateBlocked):
                run_pipeline.stage_compile("ep999")
            ff.assert_not_called()

    def test_all_passed_compiles_every_beat_in_order(self):
        self._beat(1, status="qa_passed", video_file=str(self.clip))
        self._beat(2, status="qa_passed", video_file=str(self.clip))
        with mock.patch.object(run_pipeline.subprocess, "run") as ff:
            run_pipeline.stage_compile("ep999")
            ff.assert_called_once()
        concat = (self.tmp / "episodes" / "ep999" / "concat.txt").read_text()
        self.assertEqual(concat.count("file '"), 2)

    def test_no_beats_is_an_error(self):
        with self.assertRaises(SystemExit):
            run_pipeline.stage_compile("ep999")


if __name__ == "__main__":
    unittest.main()
