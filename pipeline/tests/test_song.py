"""song.py: Gemini song brief + fetching the song the owner shares back."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import song  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class TestSong(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ep = self.tmp / "episodes" / "ep007"
        self.ep.mkdir(parents=True)
        self.script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        (self.ep / "master_script.json").write_text(json.dumps(self.script))

    def tone(self, seconds, name="g.mp3"):
        f = self.tmp / name
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=d={seconds}", str(f)], check=True)
        return f

    def test_brief_times_the_sung_part_to_the_song_scenes(self):
        out = song.brief("ep007", episodes_dir=self.tmp / "episodes", out_root=self.tmp)
        self.assertEqual(out, self.tmp / "output" / "Episode 7" / "song_request.txt")
        text = out.read_text()
        self.assertIn("exactly 1:30 (90 seconds)", text)        # last scene ends 1:30
        self.assertIn("- 0:50-1:00: the sung lyrics", text)      # the one song scene
        for line in self.script["song"]["lyrics"]:
            self.assertIn(line, text)
        self.assertIn("100% original melody", text)

    def test_fetch_saves_the_song_where_the_assembler_looks(self):
        r = song.fetch("ep007", str(self.tone(90)), episodes_dir=self.tmp / "episodes")
        self.assertEqual(Path(r["file"]), self.ep / "song.mp3")
        self.assertEqual(r["episode_seconds"], 90)
        import assemble_episode
        self.assertEqual(assemble_episode.find_song(self.ep), self.ep / "song.mp3")

    def mixed(self, parts):
        """[(seconds, frequency)] joined: low tones stand in for instruments,
        2 kHz for the singing voice band."""
        files = []
        for i, (d, hz) in enumerate(parts):
            f = self.tmp / f"part{i}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={hz}:d={d}", str(f)], check=True)
            files.append(f)
        lst = self.tmp / "parts.txt"
        lst.write_text("".join(f"file '{f}'\n" for f in files))
        out = self.tmp / "mixed.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), str(out)], check=True)
        return out

    def test_singing_is_found_where_the_voice_band_is(self):
        f = self.mixed([(20, 200), (15, 2000), (25, 200)])
        self.assertEqual(song.sung_window(f), (20.0, 35.0))

    def test_check_names_what_to_ask_gemini_for(self):
        from unittest import mock
        f = self.mixed([(50, 200), (10, 2000), (30, 200)])  # sung 0:50-1:00 = the song scene
        with mock.patch("beat_sync.detect_beats", return_value={"tempo": 110.0, "duration": 90.0}):
            self.assertEqual(song.check(f, self.script)["notes"], [])
        with mock.patch("beat_sync.detect_beats", return_value={"tempo": 70.0, "duration": 40.0}):
            notes = song.check(f, self.script)["notes"]
        self.assertTrue(any("ask Gemini for exactly 1:30" in n for n in notes), notes)
        self.assertTrue(any("tempo 70 BPM" in n for n in notes), notes)
        late = self.mixed([(70, 200), (10, 2000), (10, 200)])
        with mock.patch("beat_sync.detect_beats", return_value={"tempo": 110.0, "duration": 90.0}):
            notes = song.check(late, self.script)["notes"]
        self.assertTrue(any("singing at 1:10-1:20" in n for n in notes), notes)

    def test_link_is_downloaded(self):
        tone = self.tone(90, "dl.m4a")

        def fake_download(url, dest):
            self.assertEqual(url, "https://example.com/song")
            return Path(shutil.copy2(tone, dest / "song_download.m4a"))
        r = song.fetch("ep007", "https://example.com/song", episodes_dir=self.tmp / "episodes",
                       download=fake_download)
        self.assertEqual(Path(r["file"]).name, "song.m4a")


class TestLinks(unittest.TestCase):
    def test_gemini_share_links_use_the_browser_reader(self):
        from unittest import mock
        with mock.patch.object(song, "_gemini_download", return_value=Path("x.m4a")) as g:
            self.assertEqual(song._download("https://share.gemini.google/IPFATDH6GE8o", Path(".")), Path("x.m4a"))
        g.assert_called_once()

    def test_drive_share_link_becomes_a_download(self):
        self.assertEqual(song._direct_url("https://drive.google.com/file/d/AbC_12-x/view?usp=sharing"),
                         "https://drive.google.com/uc?export=download&id=AbC_12-x")
        self.assertEqual(song._direct_url("https://x.com/a.mp3"), "https://x.com/a.mp3")


if __name__ == "__main__":
    unittest.main()
