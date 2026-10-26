"""AI upscaling (upscale.py) with a stand-in for realesrgan-ncnn-vulkan."""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import upscale  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

# Same command line as realesrgan-ncnn-vulkan (-i/-o file or folder, -s scale);
# resizes with PIL instead of the GPU model.
FAKE_ENGINE = f"""#!{sys.executable}
import sys
from pathlib import Path
from PIL import Image
a = sys.argv[1:]
src, dst, scale = Path(a[a.index("-i") + 1]), Path(a[a.index("-o") + 1]), int(a[a.index("-s") + 1])
pairs = [(p, dst / (p.stem + ".jpg")) for p in sorted(src.iterdir())] if src.is_dir() else [(src, dst)]
for p, q in pairs:
    im = Image.open(p)
    im.resize((im.width * scale, im.height * scale)).save(q)
"""
BROKEN_ENGINE = "#!/bin/sh\necho 'vkCreateInstance failed -9' >&2\necho 'invalid gpu device' >&2\nexit 255\n"


def _engine(folder: Path, body: str) -> Path:
    exe = folder / "realesrgan-ncnn-vulkan"
    exe.write_text(body)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return exe


def _clip(out: Path, seconds=1.0, size="640x360"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=24:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
    return out


class TestBackground(unittest.TestCase):
    def test_starts_a_detached_job_only_when_there_is_an_engine(self):
        tmp = Path(tempfile.mkdtemp(prefix="bg_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        clip = tmp / "c.mp4"
        clip.write_bytes(b"x")
        started = []
        with mock.patch.object(upscale, "find_engine", return_value=None):
            self.assertFalse(upscale.start_background(clip, popen=lambda *a, **k: started.append(a)))
        with mock.patch.object(upscale, "find_engine", return_value=tmp / "engine"), \
                mock.patch.object(upscale, "CACHE", tmp / "cache"):
            self.assertTrue(upscale.start_background(clip, popen=lambda cmd, **k: started.append((cmd, k))))
        cmd, kw = started[0]
        self.assertEqual(cmd[-2:], ["--clip", str(clip.resolve())])
        self.assertTrue(kw.get("start_new_session") or kw.get("creationflags"))


class TestScaleFor(unittest.TestCase):
    def test_smallest_scale_that_reaches_4k(self):
        self.assertEqual(upscale.scale_for(1080, 2160), 2)
        self.assertEqual(upscale.scale_for(720, 2160), 3)
        self.assertEqual(upscale.scale_for(480, 2160), 4)
        self.assertEqual(upscale.scale_for(360, 2160), 4)  # model max; the resize does the rest
        self.assertEqual(upscale.scale_for(2160, 2160), 1)


@unittest.skipIf(os.name == "nt" or not HAVE_FFMPEG, "needs ffmpeg and a POSIX shell")
class TestUpscaleVideo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="upscale_t_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.engine = _engine(self.tmp, FAKE_ENGINE)

    def test_upscales_keeps_timing_and_sound_and_caches(self):
        src = _clip(self.tmp / "c.mp4")
        calls = []

        def runner(cmd, **kw):
            calls.append(cmd)
            return subprocess.run(cmd, **kw)
        out = upscale.upscale_video(src, 1080, self.engine, cache=self.tmp / "cache", runner=runner)
        info = upscale._probe(out)
        self.assertEqual((info["width"], info["height"]), (1920, 1080))
        self.assertAlmostEqual(info["fps"], 24, delta=0.01)
        streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                                  "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
        self.assertIn("audio", streams)
        self.assertEqual(len(calls), 1)
        again = upscale.upscale_video(src, 1080, self.engine, cache=self.tmp / "cache", runner=runner)
        self.assertEqual(again, out)
        self.assertEqual(len(calls), 1, "second run must come from the cache")

    def test_big_enough_clip_is_left_alone(self):
        src = _clip(self.tmp / "big.mp4", size="1280x720")
        self.assertEqual(upscale.upscale_video(src, 720, self.engine, cache=self.tmp / "cache"), src)

    def test_engine_failure_raises(self):
        broken = self.tmp / "broken"
        broken.mkdir()
        with self.assertRaises(upscale.UpscaleFailed) as e:
            upscale.upscale_video(_clip(self.tmp / "c.mp4"), 1080, _engine(broken, BROKEN_ENGINE),
                                  cache=self.tmp / "cache")
        self.assertIn("invalid gpu device", str(e.exception))

    def test_speed_and_work_left(self):
        self.assertGreater(upscale.seconds_per_frame(self.engine, 320, 180, 2), 0)
        src = _clip(self.tmp / "c.mp4", seconds=1.0)
        left = upscale.work_left(src, 1080, cache=self.tmp / "cache")
        self.assertEqual((left["scale"], left["height"]), (3, 360))
        self.assertAlmostEqual(left["frames"], 25, delta=2)
        upscale.upscale_video(src, 1080, self.engine, cache=self.tmp / "cache")
        self.assertIsNone(upscale.work_left(src, 1080, cache=self.tmp / "cache"))  # cached now

    def test_self_test(self):
        self.assertIsNone(upscale.self_test(self.engine))
        broken = self.tmp / "broken"
        broken.mkdir()
        self.assertEqual(upscale.self_test(_engine(broken, BROKEN_ENGINE)), "invalid gpu device")


@unittest.skipIf(os.name == "nt" or not HAVE_FFMPEG, "needs ffmpeg and a POSIX shell")
class TestAssembleUpscaled(unittest.TestCase):
    def _assemble(self, engine_body: str, **assembly) -> dict:
        import assemble_episode as ae
        from test_voices import fake_tts
        tmp = Path(tempfile.mkdtemp(prefix="upasm_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        engine = _engine(tmp, engine_body)
        approved, ep_dir = tmp / "approved", tmp / "episodes" / "ep963"
        approved.mkdir()
        ep_dir.mkdir(parents=True)
        (ep_dir / "master_script.json").write_text(json.dumps(
            {"episode_id": "ep963", "scenes": [{"id": 1, "dialogue": []}, {"id": 2, "dialogue": []}]}))
        for i in (1, 2):
            clip = _clip(tmp / f"c{i}.mp4", 2)
            (approved / f"ep963_beat_{i:02d}.json").write_text(
                json.dumps({"status": "qa_passed", "judged_by": "claude_code", "video_file": str(clip)}))
        config = json.loads(json.dumps(ae.CONFIG))
        config["video"].update(width=1280, height=720)
        config["assembly"] = {"intro": str(tmp / "no_intro.mp4"), "work_width": 640, "work_height": 360,
                              "upscaler_path": str(engine), **assembly}
        with mock.patch.object(ae, "CONFIG", config), \
                mock.patch.object(ae.voices, "_edge_tts", fake_tts(0.5)), \
                mock.patch.object(ae.voices, "CACHE", tmp / "voice_cache"), \
                mock.patch.object(upscale, "CACHE", tmp / "upscale_cache"):
            out = ae.assemble("ep963", approved, tmp / "episodes")
        info = ae.probe(out)
        self.assertEqual((info["width"], info["height"]), (1280, 720))
        return json.loads((ep_dir / "cut_review.json").read_text())

    def test_shots_are_redrawn_at_output_size(self):
        review = self._assemble(FAKE_ENGINE)
        self.assertEqual(review["upscale"]["engine"], "realesrgan-ncnn-vulkan realesr-animevideov3")
        self.assertEqual(review["upscale"]["fallback"], [])

    def test_too_slow_gpu_falls_back(self):
        review = self._assemble(FAKE_ENGINE, upscale_max_minutes=0)
        self.assertIsNone(review["upscale"]["engine"])
        self.assertIn("would take about", review["upscale"]["skipped"])
        self.assertIn("estimated_minutes", review["upscale"])

    def test_no_gpu_falls_back_to_the_sharpened_resize(self):
        review = self._assemble(BROKEN_ENGINE)
        self.assertIsNone(review["upscale"]["engine"])
        self.assertIn("invalid gpu device", review["upscale"]["skipped"])


if __name__ == "__main__":
    unittest.main()
