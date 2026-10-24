"""voices.py: fixed character voices, timed like captions (TTS faked)."""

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

import voices  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg"))


def fake_tts(seconds=1.0):
    calls = []

    def tts(text, voice, out_mp3):
        calls.append((text, voice["name"]))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"sine=frequency=500:duration={seconds}", str(out_mp3)], check=True)
    tts.calls = calls
    return tts


class TestVoiceAssignment(unittest.TestCase):
    def test_every_character_has_a_fixed_voice(self):
        for entry in voices.canon.BIBLE["characters"].values():
            self.assertIn("name", voices.voice_for(entry["name"]), entry["name"])

    def test_aliases_get_the_same_voice(self):
        self.assertEqual(voices.voice_for("Vroom"), voices.voice_for("Viv"))
        self.assertEqual(voices.voice_for("Flamewhelp"), voices.voice_for("Flamewelp"))

    def test_robots_sound_robotic_and_differ(self):
        names = {voices.voice_for(n)["name"] for n in ("Turbo", "Bolt", "Zoom-Bot")}
        self.assertEqual(len(names), 3)
        self.assertTrue(all(voices.voice_for(n).get("effect") == "robot" for n in ("Turbo", "Bolt")))

    def test_narrator_and_unknown(self):
        self.assertEqual(voices.voice_for("Narrator")["name"], "en-US-AriaNeural")
        with self.assertRaises(voices.VoiceFailed):
            voices.voice_for("Princess Sparkle")


class TestCues(unittest.TestCase):
    def test_lines_spread_over_their_shot_and_match_captions(self):
        scenes = [{"dialogue": [{"speaker": "Viv", "line": "Uh oh!"}, {"speaker": "Mom", "line": "Switch it off!"}]},
                  {"dialogue": []}]
        cues = voices.dialogue_cues(scenes, [(5.0, 15.0), (15.0, 25.0)])
        self.assertEqual([(round(c["start"], 2), c["speaker"]) for c in cues], [(5.15, "Viv"), (10.15, "Mom")])
        srt = voices.captions_srt(cues)
        self.assertIn("00:00:05,150 --> 00:00:09,850\nUh oh!", srt)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class TestTrack(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="voices_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_track_is_episode_length_and_lines_are_cached(self):
        tts = fake_tts(1.0)
        cues = [{"start": 1.0, "end": 4.0, "speaker": "Viv", "line": "Hi Mom!"},
                {"start": 5.0, "end": 8.0, "speaker": "Turbo", "line": "Beep beep!"}]
        out = self.tmp / "d.wav"
        report = voices.build_dialogue_track(cues, 10.0, out, cache=self.tmp / "c", tts=tts)
        self.assertAlmostEqual(voices._duration(out), 10.0, delta=0.1)
        self.assertEqual(report["overruns"], [])
        self.assertEqual([c[1] for c in tts.calls], ["en-US-AnaNeural", "en-US-GuyNeural"])
        voices.build_dialogue_track(cues, 10.0, out, cache=self.tmp / "c", tts=tts)
        self.assertEqual(len(tts.calls), 2, "second build reuses the cached lines")

    def test_long_line_is_flagged(self):
        cues = [{"start": 1.0, "end": 2.0, "speaker": "Mom", "line": "A very long line"}]
        report = voices.build_dialogue_track(cues, 6.0, self.tmp / "d.wav", cache=self.tmp / "c",
                                             tts=fake_tts(3.0))
        self.assertEqual(len(report["overruns"]), 1)


if __name__ == "__main__":
    unittest.main()
