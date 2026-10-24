"""Only a script the story editor passed, unchanged, becomes Muse prompts."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import story_review  # noqa: E402
import timeline_parser  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"


class TestStoryLock(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lock_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ep = self.tmp / "episodes" / "ep980"
        self.ep.mkdir(parents=True)
        self.script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        (self.ep / "master_script.json").write_text(json.dumps(self.script))
        p = mock.patch.object(timeline_parser, "BASE", self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_no_review_blocks_prompts(self):
        with self.assertRaises(story_review.StoryNotPassed):
            timeline_parser.parse_episode("ep980")
        self.assertFalse((self.ep / "beats.json").exists())

    def test_failed_review_blocks_prompts(self):
        story_review.save_review(self.ep, self.script, {"verdict": "fail", "scores": {"hook": 5}}, [])
        with self.assertRaises(story_review.StoryNotPassed):
            timeline_parser.parse_episode("ep980")

    def test_passed_review_of_this_exact_script_builds_prompts(self):
        story_review.save_review(self.ep, self.script, {"verdict": "pass", "scores": {}}, [])
        self.assertTrue(timeline_parser.parse_episode("ep980").exists())

    def test_edit_after_review_blocks_prompts(self):
        story_review.save_review(self.ep, self.script, {"verdict": "pass", "scores": {}}, [])
        self.script["title"] = "changed afterwards"
        (self.ep / "master_script.json").write_text(json.dumps(self.script))
        with self.assertRaises(story_review.StoryNotPassed) as e:
            timeline_parser.parse_episode("ep980")
        self.assertIn("changed after", str(e.exception))


if __name__ == "__main__":
    unittest.main()
