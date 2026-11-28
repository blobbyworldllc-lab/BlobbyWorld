"""weekly_run.py: compile from the media library, upload private + made for kids,
never twice, and release only with an approver. Uses tiny ffmpeg test clips and a
fake YouTube; nothing reaches the network."""

import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

import make_lyrics
import package_episode
import weekly_run as wr

FFMPEG = shutil.which("ffmpeg")


def clip(path: Path, seconds: float, audio: bool = True, size: str = "320x240"):
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", f"testsrc=size={size}:rate=25:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-shortest"]
    subprocess.run(cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


class FakeRequest:
    def __init__(self, result):
        self.result = result

    def next_chunk(self):
        return None, self.result

    def execute(self):
        return self.result


class FakeYouTube:
    def __init__(self):
        self.inserts, self.updates, self.thumbs = [], [], []

    def videos(self):
        return self

    def thumbnails(self):
        yt = self

        class T:
            def set(self, videoId, media_body):
                yt.thumbs.append(videoId)
                return FakeRequest({})
        return T()

    def insert(self, part, body, media_body):
        self.inserts.append(body)
        return FakeRequest({"id": f"vid{len(self.inserts)}"})

    def update(self, part, body):
        self.updates.append(body)
        return FakeRequest({})


PLAN = {
    "timezone": "America/New_York", "min_minutes": 25,
    "songs": {"a": "Song A", "b": "Song B", "c": "Song C", "new": "New Song"},
    "weeks": [
        {"week": 1, "upload": "2026-12-07", "new_song": "new", "lesson": "Taking turns",
         "compilation": {"title": "Robot Songs for Kids | Blobby World", "songs": ["new", "a", "b", "c", "gone"]}},
        {"week": 2, "upload": "2026-12-14", "new_song": "x", "lesson": "Sorry",
         "compilation": {"title": "Kindness Songs for Kids | Blobby World", "songs": ["a", "gone"]}},
    ],
}


def fake_media(path, mimetype):
    return path


def no_words(path):
    raise make_lyrics.LyricsProblem("only 0 words heard")


def sung_words(path):
    words, t = [], 0.0
    for i in range(24):
        words.append({"word": f"la{i}" + ("." if i % 6 == 5 else ""), "start": t, "end": t + 0.03, "prob": 0.9})
        t += 0.04
    return words


@unittest.skipUnless(FFMPEG, "ffmpeg not installed")
class TestWeeklyRun(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data, True)
        lib = self.data / "media"
        lib.mkdir()
        clip(lib / "song--new.mp4", 1.5)
        clip(lib / "song--a.mp4", 1.0, size="640x360")
        clip(lib / "song--b.mp4", 1.0, audio=False)
        clip(lib / "song--c.mp4", 1.0)
        (lib / "song--a.srt").write_text("1\n00:00:00,000 --> 00:00:00,900\nla la la\n", encoding="utf-8")
        clip(lib / "week1--short_1.mp4", 1.0, size="240x426")
        self._free = wr._free_gb
        wr._free_gb = lambda p: 100.0
        self.addCleanup(setattr, wr, "_free_gb", self._free)
        self._tr = make_lyrics.transcribe
        make_lyrics.transcribe = no_words
        self.addCleanup(setattr, make_lyrics, "transcribe", self._tr)

    def test_run_uploads_private_made_for_kids_with_chapters(self):
        yt = FakeYouTube()
        ws = wr.run_week(PLAN["weeks"][0], PLAN, self.data, yt=yt, media=fake_media)
        self.assertEqual(set(ws["uploads"]), {"new_song", "short_1", "compilation"})
        for body in yt.inserts:
            self.assertEqual(body["status"]["privacyStatus"], "private")
            self.assertTrue(body["status"]["selfDeclaredMadeForKids"])
            self.assertNotIn("publishAt", body["status"])
        comp = yt.inserts[-1]
        self.assertEqual(comp["snippet"]["title"], "Robot Songs for Kids | Blobby World")
        desc = comp["snippet"]["description"]
        self.assertIn("0:00 New Song", desc)
        self.assertIn("Song A (Sing-Along)", desc)  # a has a lyrics file
        # new, a, a sing-along, b, c, then the new song once more to get nearer 25 min
        self.assertEqual(ws["compilation"]["chapters"], 6)
        self.assertIn("New Song (One More Time!)", desc)
        self.assertEqual(ws["compilation"]["missing_songs"], ["gone"])
        self.assertAlmostEqual(ws["compilation"]["seconds"], 7.5, delta=1)
        self.assertTrue(any("under the 25 min" in n for n in ws["notes"]))
        self.assertFalse((self.data / "work" / "week1").exists())  # work files wiped
        self.assertTrue(ws["completed_at"])

    def test_short_week_is_filled_from_fill_list_then_library(self):
        plan = dict(PLAN, min_minutes=0.08, max_minutes=0.2)  # 4.8 s .. 12 s
        week = {"week": 1, "new_song": "new", "compilation": {"songs": ["new"], "fill": ["c"]}}
        order, _ = wr.compilation_order(week, plan, self.data / "media")
        names = [s + label for s, label, *_ in order]
        self.assertEqual(names[:2], ["new", "c"])  # the week's song, then its fill list
        self.assertIn("a (Sing-Along)", names)     # then the library, sung + sing-along
        self.assertGreaterEqual(sum(d for *_, d in order), 4.8)

    def test_never_over_max_minutes(self):
        plan = dict(PLAN, min_minutes=0.04, max_minutes=0.05)  # at most 3 s
        week = {"week": 1, "new_song": "new", "compilation": {"songs": ["new", "a", "b", "c"]}}
        order, _ = wr.compilation_order(week, plan, self.data / "media")
        self.assertEqual([s + label for s, label, *_ in order], ["new", "a"])
        self.assertLessEqual(sum(d for *_, d in order), 3)

    def test_later_weeks_new_song_is_not_used_early(self):
        plan = dict(PLAN, weeks=[{"week": 1, "new_song": "new"}, {"week": 2, "new_song": "c"}])
        week = {"week": 1, "new_song": "new", "compilation": {"songs": ["new"], "fill": ["c"]}}
        order, _ = wr.compilation_order(week, plan, self.data / "media")
        self.assertNotIn("c", [s for s, *_ in order])

    def test_lyrics_made_once_and_hand_made_wins(self):
        lib = self.data / "media"
        calls = []

        def tr(path):
            calls.append(path.name)
            return sung_words(path)
        got = wr.ensure_lyrics(["new", "a", "b"], lib, tr)
        self.assertEqual(got, {"new": "made", "a": "hand-made", "b": "made"})
        srt = (lib / "song--new.auto.srt").read_text(encoding="utf-8")
        self.assertIn("00:00:00,000 --> ", srt)
        self.assertEqual(wr.song_files(lib, "new")[1].name, "song--new.auto.srt")
        self.assertEqual(wr.song_files(lib, "a")[1].name, "song--a.srt")
        self.assertEqual(wr.ensure_lyrics(["new"], lib, tr), {"new": "automatic"})
        self.assertEqual(len(calls), 2)  # not heard again

    def test_song_without_usable_words_is_not_retried(self):
        lib = self.data / "media"
        calls = []

        def tr(path):
            calls.append(1)
            return no_words(path)
        self.assertEqual(wr.ensure_lyrics(["c"], lib, tr), {"c": "only 0 words heard"})
        wr.ensure_lyrics(["c"], lib, tr)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(wr.song_files(lib, "c")[1])

    def test_rerun_never_uploads_twice(self):
        yt = FakeYouTube()
        wr.run_week(PLAN["weeks"][0], PLAN, self.data, yt=yt, media=fake_media)
        n = len(yt.inserts)
        wr.run_week(PLAN["weeks"][0], PLAN, self.data, yt=yt, media=fake_media)
        self.assertEqual(len(yt.inserts), n)

    def test_too_few_songs_stops_before_any_upload(self):
        for slug in ("b", "c", "new"):  # a library this thin cannot fill a compilation
            (self.data / "media" / f"song--{slug}.mp4").unlink()
        yt = FakeYouTube()
        with self.assertRaises(wr.WeeklyStop):
            wr.run_week(PLAN["weeks"][1], PLAN, self.data, yt=yt, media=fake_media)
        self.assertEqual(yt.inserts, [])

    def test_dry_run_uploads_nothing(self):
        ws = wr.run_week(PLAN["weeks"][0], PLAN, self.data, yt=None, media=fake_media, dry_run=True)
        self.assertEqual(ws["uploads"], {})

    def test_release_needs_approver_then_makes_week_public(self):
        yt = FakeYouTube()
        wr.run_week(PLAN["weeks"][0], PLAN, self.data, yt=yt, media=fake_media)
        with self.assertRaises(ValueError):
            wr.release_week(1, "", self.data, yt=yt)
        self.assertEqual(yt.updates, [])
        ws = wr.release_week(1, "vijay", self.data, yt=yt)
        self.assertEqual(len(yt.updates), 3)
        for body in yt.updates:
            self.assertEqual(body["status"]["privacyStatus"], "public")
            self.assertTrue(body["status"]["selfDeclaredMadeForKids"])
        self.assertEqual(ws["released"]["compilation"]["approved_by"], "vijay")
        wr.release_week(1, "vijay", self.data, yt=yt)
        self.assertEqual(len(yt.updates), 3)  # not twice

    def test_report_names_private_links_and_release_command(self):
        yt = FakeYouTube()
        ws = wr.run_week(PLAN["weeks"][0], PLAN, self.data, yt=yt, media=fake_media)
        text = wr.report(PLAN["weeks"][0], ws)
        self.assertIn("https://youtu.be/vid", text)
        self.assertIn("private, made for kids", text)
        self.assertIn("release --week 1", text)


class TestPlan(unittest.TestCase):
    def test_pick_week_by_upload_day(self):
        self.assertEqual(wr.pick_week(PLAN, date(2026, 12, 6), {})["week"], 1)
        self.assertIsNone(wr.pick_week(PLAN, date(2026, 11, 28), {}))
        done = {"week1": {"completed_at": "x"}}
        self.assertEqual(wr.pick_week(PLAN, date(2026, 12, 7), done)["week"], 2)
        self.assertIsNone(wr.pick_week(PLAN, date(2027, 1, 10), {}))

    def test_real_plan_is_consistent(self):
        plan = wr.load_plan()
        for w in plan["weeks"]:
            title = w["compilation"]["title"]
            self.assertLessEqual(len(title), 100)
            self.assertIsNone(package_episode.title_opener_problem(title), title)
            self.assertIn(w["new_song"], plan["songs"])
            self.assertEqual(w["compilation"]["songs"][0], w["new_song"])  # every week opens new
            for s in w["compilation"]["songs"]:
                self.assertIn(s, plan["songs"])
            date.fromisoformat(w["upload"])
        json.dumps(plan)


if __name__ == "__main__":
    unittest.main()
