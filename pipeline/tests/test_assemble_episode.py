"""assemble_episode.py with real (small) ffmpeg media."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assemble_episode as ae  # noqa: E402
from clip_gate import QAGateBlocked  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _clip(out: Path, seconds: float, video="testsrc2", audio="sine=frequency=440"):
    a = ["-f", "lavfi", "-i", f"{audio}:duration={seconds}"] if audio else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                    "-i", f"{video}=size=640x360:rate=24:duration={seconds}" if video != "black"
                    else f"color=c=black:size=640x360:rate=24:duration={seconds}", *a,
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    *(["-c:a", "aac"] if audio else []), "-shortest", str(out)], check=True)
    return out


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class TestAssembleEpisode(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="assemble_"))
        self.approved = self.tmp / "approved"
        self.approved.mkdir()
        self.ep_dir = self.tmp / "episodes" / "ep960"
        self.ep_dir.mkdir(parents=True)
        self.intro = _clip(self.tmp / "intro.mp4", 1.5, audio="sine=frequency=880")
        script = {"episode_id": "ep960", "scenes": [
            {"id": 1, "dialogue": [{"speaker": "Viv", "line": "Zoom-Bot, the bubbles are escaping!"}]},
            {"id": 2, "dialogue": []},
            {"id": 3, "dialogue": [{"speaker": "Mom", "line": "Turn it off first!"},
                                   {"speaker": "Viv", "line": "Yay!"}]},
        ]}
        (self.ep_dir / "master_script.json").write_text(json.dumps(script))
        self.clips = [_clip(self.tmp / f"c{i}.mp4", 3) for i in (1, 2, 3)]
        self.config = json.loads(json.dumps(ae.CONFIG))
        self.config["video"].update(width=640, height=360)
        self.config["assembly"] = {"intro": str(self.intro), "work_width": 640, "work_height": 360}
        p = mock.patch.object(ae, "CONFIG", self.config)
        p.start()
        self.addCleanup(p.stop)
        # Voices without the network: a short tone per line, fresh cache per test.
        from test_voices import fake_tts
        self.tts = fake_tts(0.8)
        for q in (mock.patch.object(ae.voices, "_edge_tts", self.tts),
                  mock.patch.object(ae.voices, "CACHE", self.tmp / "voice_cache")):
            q.start()
            self.addCleanup(q.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _pass_all(self, clips=None):
        for i, c in enumerate(clips or self.clips, 1):
            (self.approved / f"ep960_beat_{i:02d}.json").write_text(
                json.dumps({"status": "qa_passed", "video_file": str(c)}))

    def _run(self):
        return ae.assemble("ep960", self.approved, self.tmp / "episodes")

    def test_builds_master_with_intro_captions_and_song(self):
        self._pass_all()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=330:duration=12", str(self.ep_dir / "song.wav")], check=True)
        out = self._run()
        info = ae.probe(out)
        self.assertAlmostEqual(info["duration"], 10.5, delta=0.3)  # 1.5 intro + 3 x 3
        self.assertEqual((info["width"], info["height"]), (640, 360))
        review = json.loads((self.ep_dir / "cut_review.json").read_text())
        self.assertEqual(review["verdict"], "pass", review)
        self.assertTrue(review["song"].endswith("song.wav"))
        srt = (self.ep_dir / "assembly" / "captions.srt").read_text()
        self.assertIn("Zoom-Bot, the bubbles are escaping!", srt)
        first = srt.split("\n")[1].split(" --> ")[0]  # e.g. 00:00:01,659
        secs = int(first[6:8]) + int(first[9:]) / 1000
        self.assertAlmostEqual(secs, 1.65, delta=0.05)  # shot 1 starts after the 1.5 s intro
        self.assertIn("Turn it off first!", srt)
        self.assertEqual([c[1] for c in self.tts.calls],
                         ["en-US-AnaNeural", "en-IN-NeerjaExpressiveNeural", "en-US-AnaNeural"])
        self.assertTrue((self.ep_dir / "assembly" / "dialogue.wav").exists())
        self.assertEqual(review["voices"]["lines"], 3)

    def test_voices_off_builds_without_dialogue_track(self):
        self.config["assembly"]["dialogue_voices"] = False
        self._pass_all()
        self._run()
        self.assertFalse((self.ep_dir / "assembly" / "dialogue.wav").exists())
        self.assertEqual(self.tts.calls, [])

    def test_refuses_unchecked_shots(self):
        self._pass_all(self.clips[:2])  # shot 3 never passed QA
        with self.assertRaises(QAGateBlocked):
            self._run()
        self.assertFalse((self.ep_dir / "assembly").exists(), "no work before the guard")

    def test_dead_air_fails_cut_review(self):
        silent = _clip(self.tmp / "silent.mp4", 3, audio=None)
        self._pass_all([self.clips[0], silent, self.clips[2]])
        with self.assertRaises(ae.CutReviewFailed) as cm:
            self._run()
        self.assertIn("dead air", str(cm.exception))

    def test_black_shot_fails_cut_review(self):
        black = _clip(self.tmp / "black.mp4", 3, video="black")
        self._pass_all([self.clips[0], black, self.clips[2]])
        with self.assertRaises(ae.CutReviewFailed) as cm:
            self._run()
        self.assertIn("black screen", str(cm.exception))


class TestCaptions(unittest.TestCase):
    def test_lines_split_across_the_shot_and_wrapped(self):
        srt = ae.build_captions(
            [{"dialogue": [{"line": "a" * 50}, {"line": "second"}]}, {"dialogue": []}],
            [(5.0, 15.0), (15.0, 25.0)])
        self.assertIn("1\n00:00:05,150 --> 00:00:09,850", srt)
        self.assertIn("2\n00:00:10,150 --> 00:00:14,850\nsecond", srt)
        self.assertEqual(srt.count("-->"), 2)


if __name__ == "__main__":
    unittest.main()
