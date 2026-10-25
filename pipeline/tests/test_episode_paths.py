"""episode_paths.py: every episode's finished files go to output/Episode <N>/."""

import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import episode_paths as ep  # noqa: E402


class TestEpisodeFolder(unittest.TestCase):
    def test_owner_folder_layout(self):
        # Laptop: C:\Users\movov\Videos\BlobbyWorld\output\Episode 7 (repo root + output\Episode N)
        self.assertEqual(ep.ROOT, BASE.parent)
        self.assertEqual(ep.output_dir("ep007", create=False), BASE.parent / "output" / "Episode 7")
        self.assertEqual(ep.output_dir("ep012", create=False).name, "Episode 12")

    def test_folder_is_created_and_files_are_delivered(self):
        root = Path(tempfile.mkdtemp())
        master = root / "ep007_final.mp4"
        master.write_bytes(b"video")
        copied = ep.deliver("ep007", [master, root / "missing.jpg"], root=root)
        self.assertEqual(copied, [root / "output" / "Episode 7" / "ep007_final.mp4"])
        self.assertEqual(copied[0].read_bytes(), b"video")

    def test_bad_episode_id_is_refused(self):
        with self.assertRaises(ValueError):
            ep.number("episode seven")


if __name__ == "__main__":
    unittest.main()
