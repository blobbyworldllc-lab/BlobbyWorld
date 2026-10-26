"""Cuts on the song's beat (beat_sync.py) and lyrics matched to the shots."""

import json
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import beat_sync  # noqa: E402
import story_lint  # noqa: E402
import timeline_parser  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"


def click_song(out: Path, bpm: float, first: float, seconds: float = 30.0) -> Path:
    """Clicks on every beat, with a louder click and a bass thump on beat 1 of each bar."""
    sr = 22050
    x = np.random.default_rng(0).normal(0, 0.01, int(sr * seconds))
    period = 60 / bpm
    for k in range(int((seconds - first) / period)):
        i = int((first + k * period) * sr)
        n = int(0.03 * sr)
        tone = 1000 if k % 4 == 0 else 700
        x[i:i + n] += (1.0 if k % 4 == 0 else 0.5) * np.sin(2 * np.pi * tone * np.arange(n) / sr) \
            * np.exp(-np.arange(n) / (0.008 * sr))
        if k % 4 == 0:
            m = int(0.15 * sr)
            x[i:i + m] += 0.8 * np.sin(2 * np.pi * 80 * np.arange(m) / sr) * np.exp(-np.arange(m) / (0.05 * sr))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32000).astype(np.int16).tobytes())
    return out


def _off_grid(t: float, first: float, period: float) -> float:
    d = (t - first) % period
    return min(d, period - d)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class TestDetectBeats(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="beats_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_finds_tempo_beats_and_bar_starts(self):
        for bpm, first in ((120, 0.31), (96, 0.05), (140, 0.6)):
            with self.subTest(bpm=bpm):
                grid = beat_sync.detect_beats(click_song(self.tmp / f"{bpm}.wav", bpm, first))
                period = 60 / bpm
                self.assertAlmostEqual(grid["tempo"], bpm, delta=1.0)
                # Within about one video frame of the real beat, all song long.
                self.assertLess(max(_off_grid(b, first, period) for b in grid["beats"]), 0.06)
                self.assertLess(max(_off_grid(b, first, 4 * period) for b in grid["downbeats"]), 0.06)

    def test_no_beat_raises(self):
        silent = self.tmp / "short.wav"
        with wave.open(str(silent), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\0\0" * 1000)
        with self.assertRaises(beat_sync.BeatSyncFailed):
            beat_sync.detect_beats(silent)


class TestSnapCuts(unittest.TestCase):
    beats = [i * 0.5 for i in range(80)]          # 120 bpm from t=0
    downbeats = [i * 2.0 for i in range(20)]      # every 4th beat

    def test_cuts_land_on_beats_and_prefer_bar_starts(self):
        cuts, report = beat_sync.snap_cuts([10.3, 9.8, 10.4], 1.0, self.beats, self.downbeats,
                                           max_trim=0.6, min_len=8)
        ends = np.cumsum([1.0] + cuts)[1:]
        for end in ends:
            self.assertAlmostEqual((end - 1.0) % 0.5, 0.0, places=3)
        self.assertEqual(report[0]["on"], "downbeat")  # 11.3 -> 11.0 (song 10.0, a bar start)
        self.assertTrue(all(r["trimmed"] <= 0.6 for r in report))

    def test_never_stretches_or_trims_too_much(self):
        cuts, report = beat_sync.snap_cuts([10.0, 10.0], 0.0, [0.0, 5.0, 25.0], [0.0], max_trim=0.6)
        self.assertEqual(cuts, [10.0, 10.0])  # no beat within 0.6s before either cut
        self.assertIsNone(report[0]["on"])

    def test_keeps_muse_minimum_length(self):
        cuts, _ = beat_sync.snap_cuts([8.2], 0.0, self.beats, self.downbeats, max_trim=0.6, min_len=8)
        self.assertEqual(cuts, [8.0])
        offbeat = [0.25 + i * 0.5 for i in range(40)]
        cuts, _ = beat_sync.snap_cuts([8.2], 0.0, offbeat, [], max_trim=0.6, min_len=8)
        self.assertEqual(cuts, [8.2])  # the beat at 7.75 would make the shot too short


class TestLyricSync(unittest.TestCase):
    def setUp(self):
        self.script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.song = next(s for s in self.script["scenes"] if s["purpose"] == "song")

    def test_sample_lyrics_are_placed_and_acted(self):
        self.assertEqual(story_lint.lint_song(self.script), ([], []))

    def test_missing_or_shuffled_lyrics_fail(self):
        self.song["lyrics"] = self.song["lyrics"][:1]
        errors, _ = story_lint.lint_song(self.script)
        self.assertTrue(any("missing" in e for e in errors), errors)
        self.song["lyrics"] = list(reversed(self.script["song"]["lyrics"]))
        errors, _ = story_lint.lint_song(self.script)
        self.assertTrue(any("out of order" in e for e in errors), errors)

    def test_lyrics_on_a_story_scene_fail(self):
        self.script["scenes"][0]["lyrics"] = ["Pop pop bubbles, one two three"]
        errors, _ = story_lint.lint_song(self.script)
        self.assertTrue(any("scene 1" in e and "only 'song' scenes" in e for e in errors), errors)

    def test_sung_move_not_shown_is_flagged(self):
        self.script["song"]["lyrics"].append("Jump up high and spin around")
        self.song["lyrics"].append("Jump up high and spin around")
        _, warnings = story_lint.lint_song(self.script)
        self.assertTrue(any("jump, spin" in w for w in warnings), warnings)
        self.song["action"] += " They jump and spin."
        _, warnings = story_lint.lint_song(self.script)
        self.assertEqual(warnings, [])

    def test_legacy_script_without_scene_lyrics_only_warns(self):
        for sc in self.script["scenes"]:
            sc.pop("lyrics")
        errors, warnings = story_lint.lint_song(self.script)
        self.assertEqual(errors, [])
        self.assertTrue(any("not placed on scenes" in w for w in warnings))

    def test_muse_prompt_carries_the_sung_words(self):
        beats = timeline_parser.build_beats("ep960", self.script)
        song_beat = next(b for b in beats if b["purpose"] == "song")
        self.assertIn("SONG:", song_beat["prompt"])
        self.assertIn("'Dance with Mommy, dance with me'", song_beat["prompt"])
        self.assertEqual(song_beat["lyrics"], self.song["lyrics"])
        self.assertNotIn("SONG:", beats[0]["prompt"])


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class TestAssembleOnTheBeat(unittest.TestCase):
    def test_every_cut_lands_on_a_beat(self):
        import assemble_episode as ae
        from test_assemble_episode import _clip
        from test_voices import fake_tts

        tmp = Path(tempfile.mkdtemp(prefix="beatcut_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        approved, ep_dir = tmp / "approved", tmp / "episodes" / "ep961"
        approved.mkdir()
        ep_dir.mkdir(parents=True)
        intro = _clip(tmp / "intro.mp4", 1.5)
        (ep_dir / "master_script.json").write_text(json.dumps(
            {"episode_id": "ep961", "scenes": [{"id": i, "dialogue": []} for i in (1, 2, 3)]}))
        for i, secs in enumerate((3.3, 3.2, 3.4), 1):
            clip = _clip(tmp / f"c{i}.mp4", secs)
            (approved / f"ep961_beat_{i:02d}.json").write_text(
                json.dumps({"status": "qa_passed", "judged_by": "claude_code", "video_file": str(clip)}))
        click_song(ep_dir / "song.wav", 120, 0.0, seconds=16)

        config = json.loads(json.dumps(ae.CONFIG))
        config["video"].update(width=640, height=360)
        config["muse"]["clip_seconds_min"] = 2
        config["assembly"] = {"intro": str(intro), "work_width": 640, "work_height": 360}
        with mock.patch.object(ae, "CONFIG", config), \
                mock.patch.object(ae.voices, "_edge_tts", fake_tts(0.5)), \
                mock.patch.object(ae.voices, "CACHE", tmp / "voice_cache"):
            ae.assemble("ep961", approved, tmp / "episodes")

        review = json.loads((ep_dir / "cut_review.json").read_text())
        self.assertAlmostEqual(review["beat_sync"]["tempo"], 120, delta=1)
        self.assertGreaterEqual(review["beat_sync"]["on_beat"], 2)
        intro_end = review["intro_seconds"]
        for _, end in review["spans"][:-1]:  # the last cut is the fade-out
            self.assertLess(_off_grid(end - intro_end, 0.0, 0.5), 0.08, review)


if __name__ == "__main__":
    unittest.main()
