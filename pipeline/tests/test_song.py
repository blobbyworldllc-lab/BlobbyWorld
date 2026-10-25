"""song.py: Gemini song brief, one-command fetch + check, follow-up prompt."""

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

import song  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"
GOOD = {"tempo": 110.0, "duration": 90.0, "beats": [i * 60 / 110 for i in range(165)]}


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class TestSong(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ep = self.tmp / "episodes" / "ep007"
        self.ep.mkdir(parents=True)
        self.script = json.loads(FIXTURE.read_text(encoding="utf-8"))   # song scene 0:50-1:00, ends 1:30
        (self.ep / "master_script.json").write_text(json.dumps(self.script))

    def mixed(self, parts, name="mixed.wav"):
        """[(seconds, Hz)]: low tones stand in for instruments, 2 kHz for singing."""
        files = []
        for i, (d, hz) in enumerate(parts):
            f = self.tmp / f"{name}.part{i}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={hz}:d={d}", str(f)],
                           check=True)
            files.append(f)
        lst = self.tmp / f"{name}.txt"
        lst.write_text("".join(f"file '{f}'\n" for f in files))
        out = self.tmp / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), str(out)],
                       check=True)
        return out

    def fetch(self, f, beats):
        with mock.patch("beat_sync.detect_beats", return_value=beats):
            return song.fetch("ep007", str(f), episodes_dir=self.tmp / "episodes", out_root=self.tmp)

    def test_brief_asks_for_the_target_bpm_and_times_the_singing(self):
        out = song.brief("ep007", episodes_dir=self.tmp / "episodes", out_root=self.tmp)
        self.assertEqual(out, self.tmp / "output" / "Episode 7" / "song_request.txt")
        text = out.read_text()
        self.assertIn(f"TEMPO: exactly {song.settings()['target_bpm']} BPM", text)
        self.assertIn("exactly 1:30 (90 seconds)", text)
        self.assertIn("- 0:50-1:00: the sung lyrics", text)
        for line in self.script["song"]["lyrics"]:
            self.assertIn(line, text)

    def test_singing_is_found_where_the_voice_band_is(self):
        self.assertEqual(song.sung_window(self.mixed([(20, 200), (15, 2000), (25, 200)])), (20.0, 35.0))

    def test_every_sung_stretch_is_reported(self):
        # ep007's 110 BPM take: singing over the opening and after the song scenes too
        f = self.mixed([(15, 2000), (40, 200), (20, 2000), (30, 200), (15, 2000), (10, 200)])
        self.assertEqual(song.sung_stretches(f), [(0.0, 15.0), (55.0, 75.0), (105.0, 120.0)])
        self.assertEqual(song.sung_stretches(self.mixed([(85, 200), (5, 2000)], "shout.wav")), [],
                         "a one-word shout at the end is not a sung stretch")

    def test_good_song_is_saved_where_the_assembler_looks(self):
        r = self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)]), GOOD)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["kept"], "song")
        self.assertTrue((self.ep / "song.wav").exists())
        self.assertNotIn("fix_file", r)
        import assemble_episode
        self.assertEqual(assemble_episode.find_song(self.ep), self.ep / "song.wav")

    def test_miss_writes_the_gemini_follow_up(self):
        r = self.fetch(self.mixed([(70, 200), (10, 2000), (10, 200)]), {**GOOD, "tempo": 96.0})
        self.assertFalse(r["ok"])
        fix = Path(r["fix_file"]).read_text()
        self.assertIn("make it exactly 110 BPM", fix)
        self.assertIn("I hear singing at 1:10-1:20; sing the lyrics only from 0:50 to 1:00", fix)
        self.assertIn("Keep the length (1:30) exactly as it is.", fix)
        self.assertIn("the song you made at 96 BPM (sung 1:10-1:20)", fix)

    def test_half_tempo_reading_counts_as_the_real_beat(self):
        r = self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)]), {**GOOD, "tempo": 55.0})
        self.assertEqual(r["tempo"], 110.0)
        self.assertTrue(r["tempo_ok"])

    def test_when_none_passes_the_lyrics_in_place_win(self):
        in_place = self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)], "a.wav"),
                              {**GOOD, "tempo": 96.0})                  # tempo off
        moved = self.fetch(self.mixed([(15, 2000), (75, 200)], "b.wav"), GOOD)    # singing off
        self.assertEqual(in_place["kept"], "song")
        self.assertEqual(moved["kept"], "candidate")
        self.assertTrue((self.ep / "song.wav").exists())

    def test_fix_prompt_starts_from_the_kept_song_when_it_is_better(self):
        self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)], "a.wav"), {**GOOD, "tempo": 96.0})
        r = self.fetch(self.mixed([(15, 2000), (75, 200)], "b.wav"), {**GOOD, "tempo": 96.0})
        self.assertEqual(r["kept"], "candidate")
        fix = Path(r["fix_file"]).read_text()
        self.assertIn("the song you made at 96 BPM (sung 0:50-1:00)", fix)
        self.assertNotIn("I hear singing", fix)

    def test_a_passing_song_is_never_replaced_by_a_failing_one(self):
        good = self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)], "a.wav"), GOOD)
        bad = self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)], "b.wav"), {**GOOD, "tempo": 80.0})
        self.assertEqual(good["kept"], "song")
        self.assertEqual(bad["kept"], "candidate")
        self.assertTrue((self.ep / "song.wav").exists() and Path(bad["file"]).exists())
        log = json.loads((self.ep / "songs.json").read_text())
        self.assertEqual([e["ok"] for e in log], [True, False])

    def test_plain_download_falls_back_to_one_piece(self):
        f = self.mixed([(2, 200)], "plain.wav")
        dest = song._get(f.as_uri(), self.tmp / "copy.wav")
        self.assertEqual(dest.read_bytes(), f.read_bytes())

    def test_several_takes_are_ranked_and_the_best_is_kept(self):
        files = {"a": self.mixed([(15, 2000), (75, 200)], "a.wav"),      # sung in the wrong place
                 "b": self.mixed([(50, 200), (10, 2000), (30, 200)], "b.wav"),  # all right
                 "c": self.mixed([(50, 200), (10, 2000), (30, 200)], "c.wav")}  # right place, slow

        with mock.patch("beat_sync.detect_beats", side_effect=lambda p: {**GOOD, "tempo": {
                "take1": 110.0, "take2": 110.0, "take3": 92.0}[Path(p).stem]}):
            r = song.fetch_many("ep007", [str(files[k]) for k in "abc"], episodes_dir=self.tmp / "episodes",
                                out_root=self.tmp)
        self.assertEqual([Path(t["file"]).stem for t in r["takes"]], ["take2", "take3", "take1"])
        self.assertTrue(r["installed"] and r["best"]["ok"])
        self.assertTrue((self.ep / "song.wav").exists())
        self.assertNotIn("fix_file", r)
        self.assertEqual(len(json.loads((self.ep / "songs.json").read_text())), 3)

    def test_clipping_is_full_scale_samples_not_a_loud_peak(self):
        loud = self.mixed([(5, 200)], "loud.wav")
        clipped = self.tmp / "clipped.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(loud), "-af", "volume=20dB", str(clipped)],
                       check=True)
        self.assertTrue(song.quality(clipped, GOOD, [])["clipping"])
        self.assertFalse(song.quality(loud, GOOD, [])["clipping"])

    def test_owner_lock_keeps_the_song_and_stops_fix_requests(self):
        self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)], "a.wav"), {**GOOD, "tempo": 96.0})
        state = song.lock("ep007", bpm=96, note="bedtime pace", episodes_dir=self.tmp / "episodes")
        self.assertEqual(state["settings"]["target_bpm"], 96)
        self.assertTrue(song.locked(self.ep))
        before = (self.ep / "song.wav").read_bytes()
        with mock.patch("beat_sync.detect_beats", return_value={**GOOD, "tempo": 96.0}):
            r = song.fetch_many("ep007", [str(self.mixed([(50, 200), (10, 2000), (30, 200)], "b.wav"))],
                                episodes_dir=self.tmp / "episodes", out_root=self.tmp)
        self.assertFalse(r["installed"])
        self.assertIn("locked", r)
        self.assertNotIn("fix_file", r)
        self.assertEqual((self.ep / "song.wav").read_bytes(), before)
        self.assertTrue(r["best"]["tempo_ok"], "the episode's own 96 BPM target applies")
        self.assertIn("TEMPO: exactly 96 BPM", song.brief("ep007", episodes_dir=self.tmp / "episodes",
                                                            out_root=self.tmp).read_text())

    def test_lock_is_void_if_the_song_file_changes(self):
        self.fetch(self.mixed([(50, 200), (10, 2000), (30, 200)], "a.wav"), GOOD)
        song.lock("ep007", episodes_dir=self.tmp / "episodes")
        (self.ep / "song.wav").write_bytes(b"something else")
        self.assertIsNone(song.locked(self.ep))
        song.unlock("ep007", episodes_dir=self.tmp / "episodes")
        self.assertNotIn("locked", json.loads((self.ep / "song.json").read_text()))

    def test_target_bpm_from_the_episode_settings_overrides_default(self):
        # per episode in pipeline/episodes/<ep>/song.json, never in master_script.json
        # (editing the approved screenplay would void the story editor's lock)
        script = {"_song": {"settings": {"target_bpm": 96}}}
        self.assertEqual(song.settings(script)["target_bpm"], 96)

    def test_song_at_the_episodes_own_target_passes_check(self):
        script = {**self.script, "_song": {"settings": {"target_bpm": 96}}}
        with mock.patch("beat_sync.detect_beats", return_value={**GOOD, "tempo": 96.0}):
            f = self.mixed([(50, 200), (10, 2000), (30, 200)])
            c = song.check(f, script)
            self.assertTrue(c["ok"])


class TestLinks(unittest.TestCase):
    def test_gemini_share_links_go_through_the_browser_reader(self):
        with mock.patch.object(song, "_gemini_media_url", return_value="https://x/m.mp4") as g, \
                mock.patch.object(song, "_get", side_effect=lambda u, d: d), \
                mock.patch.object(song.subprocess, "run"), mock.patch.object(Path, "unlink"):
            out = song._download("https://share.gemini.google/IPFATDH6GE8o", Path("/tmp"))
        g.assert_called_once()
        self.assertEqual(out.name, "song_download.m4a")

    def test_drive_share_link_becomes_a_download(self):
        self.assertEqual(song._direct_url("https://drive.google.com/file/d/AbC_12-x/view?usp=sharing"),
                         "https://drive.google.com/uc?export=download&id=AbC_12-x")


if __name__ == "__main__":
    unittest.main()
