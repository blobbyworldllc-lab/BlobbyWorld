"""Preschool physical/anatomical plausibility cases, now enforced by the general rules in story_lint.lint_world
(and the world_model engine) instead of per-character patterns."""

import unittest
import story_lint


def _sample_script(action: str, end_state: str = "", characters=None):
    return {
        "title": "Test Episode",
        "logline": "A test story.",
        "story": {
            "goal": "Brush teeth before bed",
            "obstacle": "Flamewelp does not want to brush",
            "resolution": "They make brushing fun together",
            "lesson": "Brushing teeth keeps our smiles clean and bright"
        },
        "scenes": [
            {
                "id": 1,
                "purpose": "hook",
                "start": "0:00",
                "end": "0:10",
                "location": "Playroom",
                "characters": characters or ["Viv", "Flamewelp"],
                "action": action,
                "end_state": end_state,
                "dialogue": []
            },
            {
                "id": 2,
                "purpose": "problem",
                "start": "0:10",
                "end": "0:20",
                "location": "Playroom",
                "characters": characters or ["Viv", "Flamewelp"],
                "action": "A normal clean problem scene.",
                "end_state": "Characters look at each other.",
                "dialogue": []
            },
            {
                "id": 3,
                "purpose": "solution",
                "start": "0:20",
                "end": "0:30",
                "location": "Playroom",
                "characters": characters or ["Viv", "Flamewelp"],
                "action": "They solve it together kindly.",
                "end_state": "All happy.",
                "dialogue": []
            },
            {
                "id": 4,
                "purpose": "celebration",
                "start": "0:30",
                "end": "0:40",
                "location": "Playroom",
                "characters": characters or ["Viv", "Flamewelp"],
                "action": "Celebration dance.",
                "end_state": "All wave.",
                "dialogue": []
            }
        ]
    }


class TestPreschoolLogicGates(unittest.TestCase):
    def test_standing_sleep_fails(self):
        s = _sample_script(
            action="Viv and Flamewelp fall asleep.",
            end_state="Viv stands beside the bed asleep with a sleepy smile."
        )
        res = story_lint.lint(s)
        self.assertTrue(any("asleep means lying in bed" in e for e in res["errors"]), res["errors"])

    def test_holding_toothbrush_while_asleep_fails(self):
        s = _sample_script(
            action="Flamewelp is sleeping in bed.",
            end_state="Flamewelp is asleep holding a red toothbrush in his hand."
        )
        res = story_lint.lint(s)
        self.assertTrue(any("asleep means lying in bed" in e for e in res["errors"]), res["errors"])

    def test_puff_from_blanket_fails(self):
        s = _sample_script(
            action="The blanket shakes and a green puff rises from under the blanket.",
            end_state="Flamewelp looks surprised."
        )
        res = story_lint.lint(s)
        self.assertTrue(any("reads as a body noise" in e for e in res["errors"]), res["errors"])

    def test_cross_brushing_fails(self):
        s = _sample_script(
            action="Viv brushes Flamewelp's teeth with the blue brush.",
            end_state="Flamewelp grins."
        )
        res = story_lint.lint(s)
        self.assertTrue(any("uses their own" in e for e in res["errors"]), res["errors"])

    def test_clean_action_and_mouth_puff_passes(self):
        s = _sample_script(
            action="Flamewelp opens his mouth and yawns, puffing a soft green cloud from his open mouth.",
            end_state="Flamewelp and Viv smile happily."
        )
        res = story_lint.lint(s)
        self.assertEqual(res["errors"], [])


if __name__ == "__main__":
    unittest.main()
