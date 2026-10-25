"""review_sheet.py with a real (tiny) ffmpeg video."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import review_sheet as rs  # noqa: E402

HAVE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@unittest.skipUnless(HAVE, "ffmpeg not installed")
class TestReviewSheet(unittest.TestCase):
    def test_sheet_thumbnail_and_facts_are_written_into_the_episode_folder(self):
        root = Path(tempfile.mkdtemp())
        out = root / "output" / "Episode 962"
        out.mkdir(parents=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=12",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=12", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", str(out / "ep962_final.mp4")], check=True)
        (out / "thumbnail.jpg").write_bytes(b"jpg")
        r = rs.review("ep962", root=root)
        info = r["videos"]["ep962_final.mp4"]
        self.assertEqual((info["width"], info["height"], info["seconds"]), (640, 360, 12.0))
        self.assertIsNotNone(info["loudness_lufs"])
        rev = root / "pipeline" / "episodes" / "ep962" / "review"
        self.assertTrue((rev / "ep962_final_sheet.jpg").stat().st_size > 1000)
        self.assertTrue((rev / "thumbnail.jpg").exists())
        self.assertEqual(json.loads((rev / "review.json").read_text())["episode"], "ep962")


if __name__ == "__main__":
    unittest.main()
