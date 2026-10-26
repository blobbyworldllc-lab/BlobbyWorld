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

    def test_ep007_as_it_was_originally_written_is_caught(self):
        import json
        fixture = Path(__file__).resolve().parent / "fixtures" / "ep007_bedroom_brushing_script.json"
        s = json.loads(fixture.read_text(encoding="utf-8"))
        self.assertTrue(story_lint.lint_world(s), "the bedroom-only brushing script must fail the new rules")

    def test_ep007_master_script_passes_all_world_lint_rules(self):
        import json
        s = json.loads((Path(__file__).resolve().parent.parent / "episodes" / "ep007" / "master_script.json")
                       .read_text(encoding="utf-8"))
        self.assertEqual(story_lint.lint_world(s), [], "the updated ep007 master script must pass all world lint rules")
        self.assertEqual(story_lint.lint(s)["errors"], [], "the updated ep007 master script must pass story lint")


if __name__ == "__main__":
    unittest.main()
