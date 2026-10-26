"""story_lint.lint_world: everyday-logic rules from the ep007 feedback."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import story_lint  # noqa: E402


def world(**kw):
    sc = {"id": 4, "location": "Cozy bedroom at night", "action": "Viv waves hello.", "end_state": "Viv smiles."}
    sc.update(kw)
    return story_lint.lint_world({"scenes": [sc]})


class TestWorldLint(unittest.TestCase):
    def test_brushing_teeth_in_the_bedroom_fails_but_the_bathroom_is_fine(self):
        self.assertTrue(world(action="Viv brushes his teeth with the blue toothbrush."))
        self.assertEqual(world(location="Bathroom sink with a round mirror",
                               action="Viv brushes his teeth with the blue toothbrush."), [])

    def test_a_brush_with_no_teeth_in_it_is_not_flagged(self):
        self.assertEqual(world(action="Viv brushes the dust off the pillow."), [])

    def test_asleep_while_standing_or_holding_fails(self):
        self.assertTrue(world(end_state="Everyone stands asleep holding their brushes."))
        self.assertEqual(world(end_state="Viv and Flamewelp sleep in their beds with sleepy smiles."), [])

    def test_gas_from_the_bottom_fails_but_a_yawn_puff_does_not(self):
        self.assertTrue(world(action="A green puff pops out of Viv's bottom."))
        self.assertEqual(world(action="Flamewelp yawns and a green puff rolls out of his mouth."), [])

    def test_nobody_brushes_another_characters_teeth(self):
        self.assertTrue(world(location="Bathroom sink", action="Viv brushes Flamewelp's teeth."))
        self.assertEqual(world(location="Bathroom sink", action="Viv brushes Viv's teeth."), [])

    def test_ep007_as_it_was_written_is_caught(self):
        import json
        s = json.loads((Path(__file__).resolve().parent / "fixtures" / "ep007_bedroom_brushing_script.json")
                       .read_text(encoding="utf-8"))
        self.assertTrue(story_lint.lint_world(s), "the bedroom-only brushing script must fail the rules")


class TestVariety(unittest.TestCase):
    def test_long_runs_look_alikes_and_one_camera_are_flagged(self):
        scenes = [{"id": i, "location": "Bright bathroom at night, sink", "camera": "Held medium shot.",
                   "action": "Viv and Flamewelp brush at the sink."} for i in range(1, 7)]
        warn = story_lint.lint_variety({"scenes": scenes})
        self.assertTrue(any("same place" in x for x in warn), warn)
        self.assertTrue(any("same picture" in x for x in warn), warn)
        self.assertTrue(any("same camera" in x for x in warn), warn)

    def test_a_varied_episode_has_no_warnings(self):
        scenes = [{"id": 1, "location": "Bedroom", "camera": "Held.", "action": "Flamewelp yawns green fuzz over beds."},
                  {"id": 2, "location": "Bathroom sink", "camera": "Slow push-in.", "action": "Viv brushes in circles."},
                  {"id": 3, "location": "Garden", "camera": "Slow pan.", "action": "Mom waves from the door."}]
        self.assertEqual(story_lint.lint_variety({"scenes": scenes}), [])


if __name__ == "__main__":
    unittest.main()
