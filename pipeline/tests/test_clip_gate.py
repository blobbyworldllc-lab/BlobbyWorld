"""
Regression tests for clip_gate.py using REAL clips rendered by ffmpeg.

Every known-bad clip must be rejected. A gate that lets any of these through
would repeat the ep003 problem: a check that exists but never says no.

Run:  python -m pytest pipeline/tests/test_clip_gate.py -q
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import clip_gate  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _render(out: Path, source: str, seconds: float, size="1280x720"):
    sep = ":" if "=" in source else "="
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
         "-i", f"{source}{sep}size={size}:rate=12", "-t", str(seconds),
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out)],
        check=True)
    return out


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe not installed")
class TestTechnicalQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="clip_gate_"))
        t = cls.tmp
        cls.good = _render(t / "good.mp4", "testsrc2", 11)
        cls.good_long = _render(t / "good_long.mp4", "testsrc2", 12.5)
        cls.black = _render(t / "black.mp4", "color=c=black", 11)
        cls.too_short = _render(t / "short.mp4", "testsrc2", 3)
        cls.too_long = _render(t / "long.mp4", "testsrc2", 16)
        cls.low_res = _render(t / "lowres.mp4", "testsrc2", 11, size="640x360")
        # Frozen: one detailed frame held for 11 s (a stalled generation).
        still = t / "still.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=1280x720", "-frames:v", "1", str(still)], check=True)
        cls.frozen = t / "frozen.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(still),
                        "-t", "11", "-r", "12", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", str(cls.frozen)], check=True)
        # Half black: generation that faded out / died midway.
        cls.half_black = t / "half_black.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=12:duration=5.5",
                        "-f", "lavfi", "-i", "color=c=black:size=1280x720:rate=12:duration=5.5",
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        str(cls.half_black)], check=True)
        # Calm scene: a soft pattern panning 2 px/s (frame change ~0.75-1.5)
        # must NOT be mistaken for frozen. Built from a formula, not ffmpeg's
        # random gradients source, whose motion changes between ffmpeg
        # versions (it measured 0.19 on one CI runner).
        cls.calm = t / "calm.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "nullsrc=size=1600x720:rate=12,"
                        "geq=lum='128+90*sin(X/120)*cos(Y/160)':cb=128:cr=128",
                        "-vf", "crop=1280:720:x='t*2':y=0", "-t", "11",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        str(cls.calm)], check=True)
        cls.corrupt = t / "corrupt.mp4"
        cls.corrupt.write_bytes(b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 40)
        cls.empty = t / "empty.mp4"
        cls.empty.write_bytes(b"")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def assertVerdict(self, video, expected, overrides=None):
        verdict, issues = clip_gate.technical_qa(video, overrides)
        self.assertEqual(verdict, expected, f"{Path(video).name}: {issues}")
        return issues

    def test_good_clip_passes(self):
        self.assertVerdict(self.good, "pass")

    def test_good_12_5s_clip_passes(self):
        self.assertVerdict(self.good_long, "pass")

    def test_calm_slow_scene_passes(self):
        self.assertVerdict(self.calm, "pass")

    def test_black_clip_fails(self):
        issues = self.assertVerdict(self.black, "fail")
        self.assertTrue(any("black" in i for i in issues))

    def test_half_black_clip_fails(self):
        issues = self.assertVerdict(self.half_black, "fail")
        self.assertTrue(any("black" in i for i in issues))

    def test_frozen_clip_fails(self):
        issues = self.assertVerdict(self.frozen, "fail")
        self.assertTrue(any("frozen" in i for i in issues))

    def test_too_short_fails(self):
        issues = self.assertVerdict(self.too_short, "fail")
        self.assertTrue(any("duration" in i for i in issues))

    def test_too_long_fails(self):
        self.assertVerdict(self.too_long, "fail")

    def test_low_resolution_fails(self):
        issues = self.assertVerdict(self.low_res, "fail")
        self.assertTrue(any("resolution" in i for i in issues))

    def test_corrupt_file_fails(self):
        self.assertVerdict(self.corrupt, "fail")

    def test_empty_file_fails(self):
        self.assertVerdict(self.empty, "fail")

    def test_missing_file_fails(self):
        self.assertVerdict(self.tmp / "does_not_exist.mp4", "fail")

    def test_config_overrides_apply(self):
        self.assertVerdict(self.too_short, "pass", {"min_seconds": 2, "max_seconds": 5})


class TestRequireQAPassed(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="clip_gate_req_"))
        self.approved = self.tmp / "approved"
        self.approved.mkdir()
        self.clip = self.tmp / "clip.mp4"
        self.clip.write_bytes(b"x")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _beat(self, beat_id, **fields):
        (self.approved / f"{beat_id}.json").write_text(json.dumps(fields))

    def test_all_passed_returns_clips_in_order(self):
        self._beat("b1", status="qa_passed", video_file=str(self.clip), judged_by="claude_code")
        self._beat("b2", status="qa_passed", video_file=str(self.clip), judged_by="gemini")
        self.assertEqual(clip_gate.require_qa_passed(["b1", "b2"], self.approved),
                         [self.clip, self.clip])

    def test_pass_without_a_judge_blocks(self):
        # ep007: flawed shots were approved while the checker was a blind
        # fallback and nothing recorded who judged them. Never again.
        self._beat("b1", status="qa_passed", video_file=str(self.clip))
        with self.assertRaises(clip_gate.QAGateBlocked) as cm:
            clip_gate.require_qa_passed(["b1"], self.approved)
        self.assertIn("no valid judge", str(cm.exception))

    def test_text_only_judge_blocks(self):
        self._beat("b1", status="qa_passed", video_file=str(self.clip), judged_by="chatgpt")
        with self.assertRaises(clip_gate.QAGateBlocked):
            clip_gate.require_qa_passed(["b1"], self.approved)

    def test_human_approval_counts_as_a_judge(self):
        self._beat("b1", status="qa_passed", video_file=str(self.clip), approved_by="human")
        self.assertEqual(clip_gate.require_qa_passed(["b1"], self.approved), [self.clip])

    def test_one_unchecked_beat_blocks_everything(self):
        self._beat("b1", status="qa_passed", video_file=str(self.clip))
        self._beat("b2", status="approved")  # generated but never QA'd: the ep003 bug
        with self.assertRaises(clip_gate.QAGateBlocked) as cm:
            clip_gate.require_qa_passed(["b1", "b2"], self.approved)
        self.assertIn("b2", str(cm.exception))

    def test_every_non_pass_status_blocks(self):
        for status in ("approved", "retry", "needs_manual_review", "qa_failed_final",
                       "QA_PASSED", "", None):
            self._beat("b1", status=status, video_file=str(self.clip))
            with self.assertRaises(clip_gate.QAGateBlocked, msg=repr(status)):
                clip_gate.require_qa_passed(["b1"], self.approved)

    def test_missing_record_blocks(self):
        with self.assertRaises(clip_gate.QAGateBlocked):
            clip_gate.require_qa_passed(["nope"], self.approved)

    def test_missing_video_file_blocks(self):
        self._beat("b1", status="qa_passed", video_file=str(self.tmp / "gone.mp4"),
                   judged_by="claude_code")
        with self.assertRaises(clip_gate.QAGateBlocked):
            clip_gate.require_qa_passed(["b1"], self.approved)

    def test_unreadable_record_blocks(self):
        (self.approved / "b1.json").write_text("{not json")
        with self.assertRaises(clip_gate.QAGateBlocked):
            clip_gate.require_qa_passed(["b1"], self.approved)


if __name__ == "__main__":
    unittest.main()
