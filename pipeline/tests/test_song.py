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
        self.assertTrue(r["length_ok"])
        import assemble_episode
        self.assertEqual(assemble_episode.find_song(self.ep), self.ep / "song.mp3")

    def test_wrong_length_is_flagged(self):
        r = song.fetch("ep007", str(self.tone(40)), episodes_dir=self.tmp / "episodes")
        self.assertFalse(r["length_ok"])
        self.assertIn("ask Gemini for exactly 1:30", r["note"])

    def test_link_is_downloaded(self):
        tone = self.tone(90, "dl.m4a")

        def fake_download(url, dest):
            self.assertEqual(url, "https://example.com/song")
            return Path(shutil.copy2(tone, dest / "song_download.m4a"))
        r = song.fetch("ep007", "https://example.com/song", episodes_dir=self.tmp / "episodes",
                       download=fake_download)
        self.assertEqual(Path(r["file"]).name, "song.m4a")


class TestLinks(unittest.TestCase):
    def test_drive_share_link_becomes_a_download(self):
        self.assertEqual(song._direct_url("https://drive.google.com/file/d/AbC_12-x/view?usp=sharing"),
                         "https://drive.google.com/uc?export=download&id=AbC_12-x")
        self.assertEqual(song._direct_url("https://x.com/a.mp3"), "https://x.com/a.mp3")


if __name__ == "__main__":
    unittest.main()
