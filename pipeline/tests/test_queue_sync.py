"""queue_sync.py: approved clips of a rewritten scene are invalidated, unchanged ones kept."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import queue_sync as qs  # noqa: E402
from clip_gate import QAGateBlocked, require_qa_passed  # noqa: E402


class TestQueueSync(unittest.TestCase):
    def test_only_rewritten_scenes_lose_their_approval(self):
        tmp = Path(tempfile.mkdtemp())
        approved, eps = tmp / "approved", tmp / "episodes"
        approved.mkdir()
        (eps / "ep972").mkdir(parents=True)
        scenes = [{"id": i, "location": "Bedroom", "action": f"Viv does thing {i}.", "end_state": "Smiling.",
                   "characters": ["Viv"]} for i in (1, 2)]
        (eps / "ep972" / "master_script.json").write_text(json.dumps({"scenes": scenes}))
        clip = tmp / "c.mp4"
        clip.write_bytes(b"x")
        for sc in scenes:
            (approved / f"ep972_beat_{sc['id']:02d}.json").write_text(json.dumps(
                {**sc, "beat_id": f"ep972_beat_{sc['id']:02d}", "status": "qa_passed", "video_file": str(clip)}))
        scenes[1]["location"] = "Bathroom sink"                       # scene 2 is rewritten
        (eps / "ep972" / "master_script.json").write_text(json.dumps({"scenes": scenes}))
        self.assertEqual(qs.invalidate_changed("ep972", approved, eps), ["ep972_beat_02"])
        rec = json.loads((approved / "ep972_beat_02.json").read_text())
        self.assertEqual((rec["status"], rec["stale_previous_status"]), (qs.STALE, "qa_passed"))
        self.assertIn("location", rec["stale_reason"])
        self.assertEqual(json.loads((approved / "ep972_beat_01.json").read_text())["status"], "qa_passed")
        with self.assertRaises(QAGateBlocked):
            require_qa_passed(["ep972_beat_01", "ep972_beat_02"], approved)
        self.assertEqual(qs.invalidate_changed("ep972", approved, eps), [], "running twice changes nothing")

    def test_wording_and_punctuation_changes_alone_do_not_invalidate(self):
        self.assertEqual(qs._norm("Viv  waves, happily!"), qs._norm("viv waves happily"))


if __name__ == "__main__":
    unittest.main()
