"""run_pipeline: the writers' room punches up once, and owner feedback is one logged, targeted revision."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import run_pipeline  # noqa: E402


class TestRoomRunsOnce(unittest.TestCase):
    """ep007, 2026-10-26: a round whose result was not adopted (applied None) did not count as
    'ran', so a one-scene owner note re-punched the whole script and the laughs score fell 10 -> 4."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="room_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.room = self.tmp / "writers_room.json"

    def test_no_file_means_not_yet_run(self):
        self.assertFalse(run_pipeline.room_already_ran(self.room))

    def test_unadopted_round_still_counts_as_run(self):
        self.room.write_text(json.dumps([{"round": 1, "applied": None}]))
        self.assertTrue(run_pipeline.room_already_ran(self.room))

    def test_adopted_round_counts_as_run(self):
        self.room.write_text(json.dumps([{"round": 1, "applied": True}]))
        self.assertTrue(run_pipeline.room_already_ran(self.room))

    def test_empty_or_corrupt_record_means_not_run(self):
        self.room.write_text("[]")
        self.assertFalse(run_pipeline.room_already_ran(self.room))
        self.room.write_text("{broken")
        self.assertFalse(run_pipeline.room_already_ran(self.room))


class TestOwnerNote(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="note_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ep = self.tmp / "episodes" / "ep999"
        self.ep.mkdir(parents=True)
        self.script = {"episode_id": "ep999",
                       "scenes": [{"id": 1, "action": "old"}, {"id": 2, "action": "keep me"}]}
        (self.ep / "master_script.json").write_text(json.dumps(self.script))
        p = mock.patch.object(run_pipeline, "BASE", self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_note_goes_through_the_writer_and_is_logged_verbatim(self):
        import creative_director
        import writers_room
        seen = {}

        def reviser(_fallback, ask=None):
            def revise(episode, script, notes):
                seen.update(episode=episode, notes=notes)
                # the writer also rewrote scene 2 although nobody asked
                return {**script, "scenes": [{"id": 1, "action": "new"}, {"id": 2, "action": "drifted"}]}
            return revise
        saved = {}
        with mock.patch.object(writers_room, "reviser", reviser), \
                mock.patch.object(creative_director, "save_master_script",
                                  lambda s: saved.update(script=s)):
            run_pipeline.apply_owner_note("ep999", "the Blobbies should pinch their noses", {1})
        self.assertIn("the Blobbies should pinch their noses", seen["notes"])
        self.assertIn("ONLY scene(s) 1", seen["notes"])
        self.assertEqual(saved["script"]["scenes"][0]["action"], "new")
        self.assertEqual(saved["script"]["scenes"][1]["action"], "keep me",
                         "a scene nobody asked about is put back exactly as it was")
        logged = json.loads((self.ep / "owner_notes.jsonl").read_text().splitlines()[-1])
        self.assertEqual(logged["note"], "the Blobbies should pinch their noses")
        self.assertEqual(logged["scenes"], [1])


class TestConfineToScenes(unittest.TestCase):
    def test_only_allowed_scenes_may_change_and_strays_are_reported(self):
        import writers_room
        original = {"episode_id": "e", "song": {"title": "A"},
                    "scenes": [{"id": 1, "a": "x"}, {"id": 2, "a": "y"}, {"id": 3, "a": "z"}]}
        revised = {"episode_id": "e", "song": {"title": "CHANGED"},
                   "scenes": [{"id": 1, "a": "X2"}, {"id": 2, "a": "Y2"}, {"id": 3, "a": "z"}]}
        out, strayed = writers_room.confine_to_scenes(original, revised, {1})
        self.assertEqual(out["scenes"], [{"id": 1, "a": "X2"}, {"id": 2, "a": "y"}, {"id": 3, "a": "z"}])
        self.assertEqual(out["song"], {"title": "A"}, "top-level fields come back too")
        self.assertEqual(strayed, [2])

    def test_a_scene_the_writer_dropped_is_kept(self):
        import writers_room
        original = {"scenes": [{"id": 1, "a": "x"}, {"id": 2, "a": "y"}]}
        out, _ = writers_room.confine_to_scenes(original, {"scenes": [{"id": 1, "a": "new"}]}, {1, 2})
        self.assertEqual(out["scenes"], [{"id": 1, "a": "new"}, {"id": 2, "a": "y"}])


class TestGateFixesStayWhereTheErrorsPoint(unittest.TestCase):
    SCRIPT = {"scenes": [{"id": i} for i in range(1, 8)]}

    def test_named_scenes_and_their_neighbours_may_change(self):
        import writers_room
        errs = ["scene 7: Flamewelp holds X but ended the previous scene holding nothing"]
        self.assertEqual(writers_room.scenes_to_fix(errs, self.SCRIPT), {6, 7})
        errs = ["scene 3: too much happens", "scene 5: brushing in bed"]
        self.assertEqual(writers_room.scenes_to_fix(errs, self.SCRIPT), {2, 3, 4, 5, 6})

    def test_an_error_naming_no_scene_opens_the_whole_script(self):
        import writers_room
        self.assertEqual(writers_room.scenes_to_fix(["the song is too long"], self.SCRIPT), set(range(1, 8)))

    def test_gate_fixes_may_still_change_top_level_fields(self):
        import writers_room
        original = {"song": {"title": "A"}, "scenes": [{"id": 1, "a": "x"}, {"id": 2, "a": "y"}]}
        revised = {"song": {"title": "B"}, "scenes": [{"id": 1, "a": "x2"}, {"id": 2, "a": "y2"}]}
        out, strayed = writers_room.confine_to_scenes(original, revised, {1}, keep_top_level=True)
        self.assertEqual(out["song"], {"title": "B"})
        self.assertEqual(out["scenes"][1], {"id": 2, "a": "y"})
        self.assertEqual(strayed, [2])


if __name__ == "__main__":
    unittest.main()
