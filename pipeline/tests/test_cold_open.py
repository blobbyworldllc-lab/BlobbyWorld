"""Cold open: a teaser of the best moment before the intro jingle."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import assemble_episode as ae  # noqa: E402
import story_lint  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"
SPANS = [(0.0, 10.0), (10.0, 20.0), (20.0, 30.0)]


def _script(cold=None, purposes=("hook", "setback", "celebration")):
    s = {"scenes": [{"id": i, "purpose": p} for i, p in enumerate(purposes, 1)]}
    if cold is not None:
        s["cold_open_scene_id"] = cold
    return s


class TestColdOpenWindow(unittest.TestCase):
    def test_uses_the_scripted_scene_ending_before_its_hold(self):
        w = ae.cold_open_window(_script(cold=1), SPANS, 3.5)
        self.assertEqual(w, {"scene_id": 1, "from": 5.5, "seconds": 3.5})

    def test_never_teases_the_ending(self):
        w = ae.cold_open_window(_script(cold=3), SPANS, 3.5)
        self.assertEqual(w["scene_id"], 2)  # falls back to the setback

    def test_picks_the_setback_when_none_is_named(self):
        self.assertEqual(ae.cold_open_window(_script(), SPANS, 3.5)["scene_id"], 2)

    def test_none_when_no_shot_fits(self):
        self.assertIsNone(ae.cold_open_window(_script(purposes=("hook", "solution", "celebration")),
                                              SPANS, 3.5))
        self.assertIsNone(ae.cold_open_window(_script(cold=2), [(0, 3), (3, 6), (6, 9)], 3.5))
        self.assertIsNone(ae.cold_open_window({"scenes": [{"id": 1}, {"id": 2}]}, SPANS, 3.5))


class TestColdOpenLint(unittest.TestCase):
    def setUp(self):
        self.script = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_sample_is_clean(self):
        result = story_lint.lint(self.script, {"clip_seconds_min": 8, "clip_seconds_max": 12})
        # The sample plays all nine shots in one room; variety warnings are tested in test_world_lint.
        result["warnings"] = [w for w in result["warnings"] if "same place" not in w]
        self.assertEqual(result, {"errors": [], "warnings": []})

    def test_spoiler_or_unknown_scene_is_an_error(self):
        last = self.script["scenes"][-1]["id"]
        self.script["cold_open_scene_id"] = last
        errors = story_lint.lint(self.script, {"clip_seconds_min": 8, "clip_seconds_max": 12})["errors"]
        self.assertTrue(any("give away the ending" in e for e in errors), errors)
        self.script["cold_open_scene_id"] = 99
        errors = story_lint.lint(self.script, {"clip_seconds_min": 8, "clip_seconds_max": 12})["errors"]
        self.assertTrue(any("99 is not a scene" in e for e in errors), errors)


def _clip(out: Path, seconds: float, colour: str):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                    "-i", f"color=c={colour}:size=640x360:rate=24:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    "-vf", "noise=alls=20:allf=t", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
    return out


def _frame_rgb(video: Path, t: float) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                          "-vf", "scale=32:18", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(18, 32, 3).astype(float).mean(axis=(0, 1))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class TestAssembleWithColdOpen(unittest.TestCase):
    def test_teaser_plays_before_the_intro_and_timings_shift(self):
        from test_voices import fake_tts
        tmp = Path(tempfile.mkdtemp(prefix="coldopen_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        approved, ep_dir = tmp / "approved", tmp / "episodes" / "ep962"
        approved.mkdir()
        ep_dir.mkdir(parents=True)
        intro = _clip(tmp / "intro.mp4", 1.5, "white")
        (ep_dir / "master_script.json").write_text(json.dumps({
            "episode_id": "ep962", "cold_open_scene_id": 2, "scenes": [
                {"id": 1, "purpose": "hook", "dialogue": []},
                {"id": 2, "purpose": "setback", "dialogue": [{"speaker": "Viv", "line": "Uh oh!"}]},
                {"id": 3, "purpose": "celebration", "dialogue": []}]}))
        for i, colour in enumerate(("blue", "red", "green"), 1):
            clip = _clip(tmp / f"c{i}.mp4", 6, colour)
            (approved / f"ep962_beat_{i:02d}.json").write_text(
                json.dumps({"status": "qa_passed", "judged_by": "claude_code", "video_file": str(clip)}))

        config = json.loads(json.dumps(ae.CONFIG))
        config["video"].update(width=640, height=360)
        config["assembly"] = {"intro": str(intro), "work_width": 640, "work_height": 360, "cold_open": True}
        with mock.patch.object(ae, "CONFIG", config), \
                mock.patch.object(ae.voices, "_edge_tts", fake_tts(0.6)), \
                mock.patch.object(ae.voices, "CACHE", tmp / "voice_cache"):
            out = ae.assemble("ep962", approved, tmp / "episodes")

        review = json.loads((ep_dir / "cut_review.json").read_text())
        self.assertEqual(review["verdict"], "pass", review["problems"])
        self.assertEqual(review["cold_open"]["scene_id"], 2)
        cold = review["cold_open"]["seconds"]
        self.assertAlmostEqual(cold, 3.5, delta=0.1)
        self.assertAlmostEqual(ae.probe(out)["duration"], cold + 1.5 + 18, delta=0.3)
        # Shots now start after teaser + intro.
        self.assertAlmostEqual(review["spans"][0][0], cold + 1.5, delta=0.1)
        # The teaser is the red setback shot; then the white intro, then the blue hook.
        r, g, b = _frame_rgb(out, 1.0)
        self.assertGreater(r, g + 60)
        self.assertGreater(min(_frame_rgb(out, cold + 0.7)), 180)
        r, g, b = _frame_rgb(out, cold + 1.5 + 1.0)
        self.assertGreater(b, r + 60)


if __name__ == "__main__":
    unittest.main()
