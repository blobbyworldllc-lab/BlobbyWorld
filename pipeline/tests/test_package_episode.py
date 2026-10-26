"""package_episode.py on a real (small) episode master; the AI is faked."""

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

import package_episode as pe  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

META = {
    "title": "Bubble Song for Kids | Viv's Machine Goes Wild | Blobby World",
    "description_hook": "Viv's bubble machine won't stop! Can Zoom-Bot save the living room?",
    "tags": ["kids cartoon", "bubbles for kids", "robot vacuum cartoon", "kids cartoon"],
    "chapters": [{"scene_id": 1, "title": "Bubble surprise"}, {"scene_id": 2, "title": "Uh-oh"},
                 {"scene_id": 3, "title": "Find the switch"}],
    "thumbnail": {"scene_ids": [1, 3], "text": "Bubble trouble!"},
    "shorts": [
        {"start_scene": 1, "end_scene": 2, "hook_banner": "Bubble trouble!", "title": "Bubble surprise! #Shorts"},
        {"start_scene": 2, "end_scene": 3, "hook_banner": "Overlap", "title": "Overlapping #Shorts"},
        {"start_scene": 3, "end_scene": 3, "hook_banner": "Find it!", "title": "Find the switch! #Shorts"},
    ],
}


def fake_ask(prompt, schema, images=None):
    if schema is pe.CROP_SCHEMA:
        return {"centers": [{"index": i, "center_x": 0.3 + 0.4 * i} for i in range(len(images))]}
    if schema is pe.PICK_SCHEMA:
        assert images and len(images) == 2
        return {"best_index": 1, "text_position": "top", "reason": "big smile"}
    return json.loads(json.dumps(META))


class TestTitleOpener(unittest.TestCase):
    """The upload title must open with the parent search phrase, never a
    character name (pipeline/benchmarks/: 0 of 150 top results are
    character-first)."""

    def test_character_first_title_is_flagged(self):
        self.assertIsNotNone(pe.title_opener_problem(
            "Flamewelp's Stinky Puffs! | Blobby World"))

    def test_search_phrase_first_title_passes(self):
        self.assertIsNone(pe.title_opener_problem(
            "Brush Your Teeth | Flamewelp's Toothbrush Song | Blobby World"))


class TestPackaging(unittest.TestCase):
    def test_chapters_start_at_zero_and_keep_10s_gaps(self):
        spans = {1: (5.0, 15.0), 2: (15.0, 20.0), 3: (20.0, 32.0)}
        ch = pe.resolve_chapters({"chapters": [{"scene_id": 1, "title": "a"},
                                               {"scene_id": 2, "title": "b"},
                                               {"scene_id": 3, "title": "c"}]}, spans)
        self.assertEqual(ch, [(0.0, "a"), (15.0, "b")], "c is only 5 s after b, dropped")

    def test_short_windows_clamped_and_non_overlapping(self):
        spans = {1: (5.0, 15.0), 2: (15.0, 25.0), 3: (25.0, 35.0)}
        wins = pe.pick_short_windows(META, spans, pe.settings())
        self.assertEqual([(w["start"], w["end"]) for w in wins], [(5.0, 25.0)],
                         "overlap dropped; a single 10 s scene is below the minimum")

    def test_crop_follows_each_shot(self):
        expr = pe.crop_x_expr([(0.0, 0.3), (10.0, 0.7), (20.0, 0.5)])
        self.assertEqual(expr,
                         "if(lt(t,10.000),min(max(0.3000*iw-ow/2,0),iw-ow),"
                         "if(lt(t,20.000),min(max(0.7000*iw-ow/2,0),iw-ow),"
                         "min(max(0.5000*iw-ow/2,0),iw-ow)))")
        self.assertEqual(pe.crop_x_expr([(0.0, 0.5)]), "min(max(0.5000*iw-ow/2,0),iw-ow)")

    def test_caption_shift_into_short(self):
        cues = [(4.0, 6.0, "before"), (6.0, 9.0, "inside"), (30.0, 31.0, "after")]
        srt = pe.shift_captions(cues, 5.0, 20.0, 0.95)
        self.assertIn("00:00:00,950 --> 00:00:01,950\nbefore", srt)
        self.assertIn("inside", srt)
        self.assertNotIn("after", srt)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class TestPackageEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="package_"))
        self.ep = self.tmp / "ep980"
        self.ep.mkdir()
        master = self.ep / "ep980_final.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=1280x720:rate=30:duration=35", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=35", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                        str(master)], check=True)
        srt = self.ep / "captions.srt"
        srt.write_text("1\n00:00:06,000 --> 00:00:08,000\nThe bubbles are escaping!\n", encoding="utf-8")
        (self.ep / "cut_review.json").write_text(json.dumps({
            "verdict": "pass", "video": str(master), "scene_ids": [1, 2, 3],
            "spans": [[5.0, 15.0], [15.0, 25.0], [25.0, 35.0]], "captions": str(srt)}))
        (self.ep / "master_script.json").write_text(json.dumps({
            "title": "Bubble Trouble", "logline": "x", "scenes": [
                {"id": i, "purpose": "hook", "action": "a"} for i in (1, 2, 3)]}))
        p = mock.patch.dict(pe.CONFIG, {"packaging": {"shorts_count": 1}})
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_builds_thumbnail_short_and_package(self):
        pkg = pe.package("ep980", self.tmp, ask=fake_ask)
        folder = self.ep / "package"
        self.assertEqual(pkg["verdict"], "pass", pkg["problems"])
        self.assertEqual(pkg["tags"], ["kids cartoon", "bubbles for kids", "robot vacuum cartoon"])
        self.assertTrue(pkg["description"].startswith("Viv's bubble machine won't stop!"))
        self.assertIn("0:00 Bubble surprise", pkg["description"])
        self.assertEqual(pkg["thumbnail_pick"]["scene_id"], 3)
        self.assertEqual(pkg["thumbnail_pick"]["text_position"], "top")
        from PIL import Image
        with Image.open(folder / "thumbnail.jpg") as im:
            self.assertEqual(im.size, (1280, 720))
        short = folder / "short_1.mp4"
        info = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                               "stream=width,height:format=duration", "-of", "json", str(short)],
                              capture_output=True, text=True).stdout
        data = json.loads(info)
        self.assertEqual((data["streams"][0]["width"], data["streams"][0]["height"]), (1080, 1920))
        # 1.2 s hook - 0.25 s crossfade + 20 s body
        self.assertAlmostEqual(float(data["format"]["duration"]), 20.95, delta=0.3)
        self.assertFalse((folder / "work").exists())
        self.assertEqual(pkg["shorts"][0]["layout"], "follow_crop")
        self.assertEqual(pkg["shorts"][0]["crop_centers"], [0.3, 0.7])  # one per shot
        self.assertTrue(pkg["made_for_kids"])

    def test_refuses_master_that_failed_cut_review(self):
        review = json.loads((self.ep / "cut_review.json").read_text())
        review["verdict"] = "fail"
        (self.ep / "cut_review.json").write_text(json.dumps(review))
        with self.assertRaises(pe.PackagingFailed):
            pe.package("ep980", self.tmp, ask=fake_ask)

    def test_ai_down_stops_packaging(self):
        def down(*a, **k):
            raise pe.PackagingFailed("AI packaging step could not run")
        with self.assertRaises(pe.PackagingFailed):
            pe.package("ep980", self.tmp, ask=down)


if __name__ == "__main__":
    unittest.main()
