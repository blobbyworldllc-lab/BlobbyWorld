"""
Story flow gate (story_lint.py), shot planner (timeline_parser.py) and the
single character canon (canon.py).

The sample script in fixtures/ is a clean episode; each test breaks one rule
and the gate must catch it.
"""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import timeline_parser  # noqa: E402
from story_lint import lint  # noqa: E402

SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "sample_master_script.json")
                    .read_text(encoding="utf-8"))


def _script():
    return copy.deepcopy(SAMPLE)


def _errors(script):
    return lint(script)["errors"]


class TestStoryGate(unittest.TestCase):
    def test_sample_passes_clean(self):
        result = lint(_script())
        # The sample plays all nine shots in one room; variety warnings are tested in test_world_lint.
        result["warnings"] = [w for w in result["warnings"] if "same place" not in w]
        self.assertEqual(result, {"errors": [], "warnings": []})

    def test_missing_story_spine_fails(self):
        s = _script()
        s["story"]["obstacle"] = ""
        self.assertTrue(any("story.obstacle" in e for e in _errors(s)))

    def test_location_jump_without_transition_fails(self):
        s = _script()
        s["scenes"][3]["location"] = "garden"
        self.assertTrue(any("jumps from" in e for e in _errors(s)))

    def test_location_change_with_transition_passes(self):
        s = _script()
        for sc in s["scenes"][3:]:
            sc["location"] = "garden"
        s["scenes"][3]["transition"] = "Viv and Zoom-Bot chase the bubbles out through the back door"
        self.assertEqual(_errors(s), [])

    def test_character_pops_in_fails(self):
        s = _script()
        s["scenes"][2]["characters"].append("Mom")  # Mom appears with no entrance
        errs = _errors(s)
        self.assertTrue(any("Mom appear" in e for e in errs), errs)

    def test_character_vanishes_fails(self):
        s = _script()
        s["scenes"][3]["characters"] = ["Zoom-Bot"]  # Viv disappears without leaving
        self.assertTrue(any("Viv disappear" in e for e in _errors(s)))

    def test_exit_then_absence_passes(self):
        s = _script()
        s["scenes"][2]["exits"] = ["Viv"]
        s["scenes"][3]["characters"] = ["Zoom-Bot"]
        s["scenes"][4]["enters"] = ["Viv"]
        self.assertEqual(_errors(s), [])

    def test_too_many_actions_in_one_shot_fails(self):
        s = _script()
        s["scenes"][1]["action"] = ("Viv jumps. Then Zoom-Bot spins. Then Mom sings. "
                                    "Then the bubbles pop.")
        self.assertTrue(any("too much happens" in e for e in _errors(s)))

    def test_repeated_shot_fails(self):
        s = _script()
        s["scenes"][4]["action"] = s["scenes"][3]["action"]
        self.assertTrue(any("repeats" in e for e in _errors(s)))

    def test_reused_clip_fails(self):
        s = _script()
        s["scenes"][4]["reuse_of"] = 4
        self.assertTrue(any("reuses another clip" in e for e in _errors(s)))

    def test_story_going_backwards_fails(self):
        s = _script()
        s["scenes"][7]["purpose"] = "problem"  # problem after the solution
        self.assertTrue(any("goes backwards" in e for e in _errors(s)))

    def test_must_open_on_hook_and_end_on_celebration(self):
        s = _script()
        s["scenes"][0]["purpose"] = "setup"
        s["scenes"][-1]["purpose"] = "solution"
        errs = _errors(s)
        self.assertTrue(any("hook" in e for e in errs))
        self.assertTrue(any("celebration" in e for e in errs))

    def test_shot_length_outside_muse_range_fails(self):
        s = _script()
        s["scenes"][0]["end"] = "0:05"
        self.assertTrue(any("Muse shots must be" in e for e in _errors(s)))

    def test_timeline_gap_fails(self):
        s = _script()
        s["scenes"][2]["start"] = "0:26"
        self.assertTrue(any("gap or overlap" in e for e in _errors(s)))

    def test_unknown_character_fails(self):
        s = _script()
        s["scenes"][0]["characters"].append("Princess Sparkle")
        self.assertTrue(any("unknown character" in e for e in _errors(s)))

    def test_four_characters_fails(self):
        s = _script()
        s["scenes"][6]["characters"].append("Blobbies")
        s["scenes"][6]["enters"] = ["Blobbies"]
        self.assertTrue(any("characters on screen" in e for e in _errors(s)))

    def test_legacy_name_resolves_to_viv(self):
        s = _script()
        s["scenes"][0]["characters"] = ["Vroom", "Zoom-Bot"]
        self.assertEqual(_errors(s), [])


class TestShotPlanner(unittest.TestCase):
    def setUp(self):
        self.beats = timeline_parser.build_beats("ep900", _script())

    def test_names_only_by_default_because_muse_knows_the_characters(self):
        lock = canon.lock_text("Viv", compact=True)
        for b in self.beats:
            self.assertIn("saved character references (intermuse_context)", b["prompt"])
            self.assertNotIn(lock, b["prompt"], b["beat_id"])
            self.assertNotIn("CHARACTERS:", b["prompt"])

    def test_describe_mode_carries_identical_lock_text(self):
        with mock.patch.dict(timeline_parser.CONFIG["muse"], {"describe_characters": True}):
            beats = timeline_parser.build_beats("ep900", _script())
        lock = canon.lock_text("Viv", compact=True)
        for b in beats:
            self.assertIn(lock, b["prompt"], b["beat_id"])
        self.assertIn("Mom > Viv > Zoom-Bot", beats[6]["prompt"])

    def test_shots_chain_to_previous_last_frame(self):
        self.assertIsNone(self.beats[0]["chain_from"])
        for prev, b in zip(self.beats, self.beats[1:]):
            self.assertEqual(b["chain_from"], prev["beat_id"])
            self.assertIn(f"LAST FRAME OF {prev['beat_id']}", b["reference_images"])
            self.assertIn(prev["end_state"].rstrip("."), b["prompt"])

    def test_transition_breaks_the_chain(self):
        s = _script()
        for sc in s["scenes"][3:]:
            sc["location"] = "garden"
        s["scenes"][3]["transition"] = "they chase the bubbles out through the back door"
        beats = timeline_parser.build_beats("ep900", s)
        self.assertIsNone(beats[3]["chain_from"])
        self.assertIn("TRANSITION:", beats[3]["prompt"])

    def test_headcount_names_everyone_in_frame(self):
        self.assertIn("exactly one of each: Mom, Viv, Zoom-Bot", self.beats[6]["prompt"])

    def test_entrance_is_spelled_out(self):
        self.assertIn("Mom walks in during the shot", self.beats[5]["prompt"])
        self.assertEqual(self.beats[5]["enters"], ["Mom"])

    def test_muse_asked_for_sound_effects_only(self):
        self.assertIn("AUDIO: sound effects and ambience only; no speech", self.beats[0]["prompt"])

    def test_beats_carry_action_for_qa(self):
        self.assertTrue(self.beats[0]["action"].startswith("Viv presses the big red button"))

    def test_no_character_sheet_required(self):
        self.assertIsNone(self.beats[0]["requires_reference"])

    def test_prompts_fit_muse_limit(self):
        limit = timeline_parser.CONFIG["muse"]["max_prompt_words"]
        for b in self.beats:
            self.assertLessEqual(len(b["prompt"].split()), limit, b["beat_id"])

    def test_bad_script_builds_no_prompts(self):
        s = _script()
        s["scenes"][3]["location"] = "garden"
        with self.assertRaises(timeline_parser.StoryGateFailed):
            timeline_parser.build_beats("ep900", s)


class TestCanon(unittest.TestCase):
    def test_aliases_resolve_to_viv(self):
        for n in ("Viv", "viv", "Vroom", "Herpet"):
            self.assertEqual(canon.canonical_name(n), "Viv")

    def test_unknown_name_raises(self):
        with self.assertRaises(KeyError):
            canon.canonical_name("Vivaan")

    def test_full_lock_covers_every_trait(self):
        text = canon.lock_text("Viv")
        for word in ("6-year-old", "skin", "hair", "t-shirt", "pants", "sneakers", "Mom's chest", "Never:"):
            self.assertIn(word, text)

    def test_lock_text_is_deterministic(self):
        self.assertEqual(canon.lock_text("Mom"), canon.lock_text("mom"))

    def test_guards_use_the_bible(self):
        """blobby_pipeline guards must not carry their own character text."""
        root = BASE.parent / "blobby_pipeline"
        for f in ("character_guard.py", "quality_gate.py"):
            src = (root / f).read_text(encoding="utf-8-sig")
            self.assertNotIn("4-year-old", src, f)
            self.assertNotIn("4yo", src, f)


class TestNewCharacters(unittest.TestCase):
    def test_dragons_and_racers_resolve(self):
        for given, name in (("Flamewelp", "Flamewelp"), ("Flamewhelp", "Flamewelp"),
                            ("Astrid", "Astrid"), ("Turbo 54", "Turbo"), ("Bolt 45", "Bolt")):
            self.assertEqual(canon.canonical_name(given), name)

    def test_script_with_dragons_passes_story_gate(self):
        s = _script()
        s["scenes"][0]["characters"] = ["Viv", "Zoom-Bot"]
        s["scenes"][5]["characters"] = ["Viv", "Zoom-Bot", "Flamewelp"]
        s["scenes"][5]["enters"] = ["Flamewelp"]
        for sc in s["scenes"][6:]:
            sc["characters"] = ["Viv", "Zoom-Bot", "Flamewelp"]
        self.assertEqual(lint(s)["errors"], [])


if __name__ == "__main__":
    unittest.main()
