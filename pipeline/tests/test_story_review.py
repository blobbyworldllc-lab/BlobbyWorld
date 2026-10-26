"""story_review.py: AI story editor loop (reviewer and writer faked)."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import llm  # noqa: E402
import story_review as sr  # noqa: E402

SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "sample_master_script.json")
                    .read_text(encoding="utf-8"))


def funny_map(script=None):
    """A laugh_map that satisfies every laughs.py rule for the script's scenes."""
    ids = [int(sc["id"]) for sc in (script or SAMPLE)["scenes"]]
    kinds = ["slapstick", "silly_sound", "surprise", "reaction"]
    out = [{"scene_id": i, "laugh": 2, "gag": kinds[n % 4]} for n, i in enumerate(ids)]
    out[-2]["laugh"], out[-2]["gag"] = 3, "callback"
    return out


def _scores(laugh_map=None, **low):
    s = {k: 8 for k in sr.CRITERIA}
    s.update(low)
    return {"scores": s, "scene_notes": [{"scene_id": 1, "problem": "slow open",
                                          "fix": "start mid-bubble-explosion"}],
            "overall_notes": ["add a gag in scene 4"], "strongest_moment": "Zoom-Bot in the bubble",
            "laugh_map": funny_map() if laugh_map is None else laugh_map}


class FakeReviewer:
    def __init__(self, *results):
        self.results, self.prompts = list(results), []

    def __call__(self, prompt, schema, **kw):
        self.prompts.append(prompt)
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return copy.deepcopy(r)


class TestStoryReview(unittest.TestCase):
    def test_strong_script_passes_without_rewrite(self):
        reviewer = FakeReviewer(_scores())
        revise = mock.Mock()
        script, result, history = sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer)
        self.assertEqual(result["verdict"], "pass")
        revise.assert_not_called()
        self.assertIn("SCRIPT:", reviewer.prompts[0])
        self.assertIn("Flamewelp", reviewer.prompts[0])

    def test_weak_script_is_rewritten_with_notes_until_it_passes(self):
        reviewer = FakeReviewer(_scores(hook=4, comedy=5), _scores())
        improved = copy.deepcopy(SAMPLE)
        improved["title"] = "Bubble Trouble 2"
        revise = mock.Mock(return_value=improved)
        script, result, history = sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(script["title"], "Bubble Trouble 2")
        notes = revise.call_args[0][2]
        self.assertIn("hook 4/10", notes)
        self.assertIn("scene 1: slow open -> start mid-bubble-explosion", notes)
        self.assertIn("Keep the strongest moment", notes)

    def test_rewrite_that_breaks_flow_is_fixed_in_place_then_reviewed(self):
        reviewer = FakeReviewer(_scores(logic=5), _scores())
        broken = copy.deepcopy(SAMPLE)
        broken["scenes"][3]["location"] = "garden"   # jump with no transition
        revise = mock.Mock(side_effect=[broken, copy.deepcopy(SAMPLE)])
        script, result, history = sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer)
        fix_call = revise.call_args_list[1][0]
        self.assertIs(fix_call[1], broken, "the fix must start from the rewrite, not the old script")
        self.assertIn("Fix ONLY these flow errors", fix_call[2])
        self.assertEqual(len(reviewer.prompts), 2)
        self.assertEqual(result["verdict"], "pass")

    def test_rewrite_still_broken_after_fix_is_sent_back_not_reviewed(self):
        reviewer = FakeReviewer(_scores(logic=5), _scores())
        broken = copy.deepcopy(SAMPLE)
        broken["scenes"][3]["location"] = "garden"
        revise = mock.Mock(side_effect=[broken, broken, copy.deepcopy(SAMPLE)])
        script, result, history = sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer)
        self.assertEqual(len(reviewer.prompts), 2, "the broken rewrite was never reviewed")
        self.assertIn("broke these flow rules", revise.call_args_list[2][0][2])
        self.assertTrue(any("rewrite_rejected" in h for h in history))
        self.assertEqual(result["verdict"], "pass")

    def test_gives_up_after_max_revisions(self):
        reviewer = FakeReviewer(_scores(hook=3), _scores(hook=4), _scores(hook=5))
        revise = mock.Mock(side_effect=lambda e, s, n: copy.deepcopy(s))
        script, result, history = sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer,
                                                       max_revisions=2)
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(revise.call_count, 2)
        self.assertEqual([h.get("scores", {}).get("hook") for h in history], [3, 4, 5])

    def test_reviewer_down_is_not_a_pass(self):
        reviewer = FakeReviewer(llm.LLMUnavailable("usage limit"))
        with self.assertRaises(sr.ReviewUnavailable):
            sr.review_and_revise("ep900", SAMPLE, None, ask=reviewer)

    def test_missing_score_is_not_a_pass(self):
        bad = _scores()
        del bad["scores"]["comedy"]
        with self.assertRaises(sr.ReviewUnavailable):
            sr.review(SAMPLE, ask=FakeReviewer(bad))

    def test_score_floor_from_config(self):
        with mock.patch.dict(sr.CONFIG, {"story_review": {"min_score": 9, "max_revisions": 0}}):
            result = sr.review(SAMPLE, ask=FakeReviewer(_scores()))
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(set(result["weak"]), set(sr.CRITERIA))


class TestSteadierEditor(unittest.TestCase):
    def test_panel_median_counts_not_one_noisy_reading(self):
        reviewer = FakeReviewer(_scores(logic=6), _scores(logic=9), _scores(logic=8))
        result = sr.review(SAMPLE, ask=reviewer, judges=3)
        self.assertEqual(len(reviewer.prompts), 3)
        self.assertEqual(result["scores"]["logic"], 8)
        self.assertEqual(sorted(p["logic"] for p in result["panel"]), [6, 8, 9])
        self.assertEqual(result["verdict"], "pass")

    def test_panel_median_still_fails_a_weak_story(self):
        reviewer = FakeReviewer(_scores(logic=6), _scores(logic=5), _scores(logic=8))
        self.assertEqual(sr.review(SAMPLE, ask=reviewer, judges=3)["verdict"], "fail")

    def test_even_panel_takes_the_lower_middle(self):
        reviewer = FakeReviewer(_scores(logic=6), _scores(logic=8))
        self.assertEqual(sr.review(SAMPLE, ask=reviewer, judges=2)["scores"]["logic"], 6)

    def test_rewrite_is_judged_against_the_previous_notes(self):
        reviewer = FakeReviewer(_scores(logic=5), _scores())
        revise = mock.Mock(side_effect=lambda e, s, n: copy.deepcopy(s))
        sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer)
        self.assertNotIn("YOUR NOTES ON THE PREVIOUS VERSION", reviewer.prompts[0])
        self.assertIn("YOUR NOTES ON THE PREVIOUS VERSION", reviewer.prompts[1])
        self.assertIn("scene 1: slow open -> start mid-bubble-explosion", reviewer.prompts[1])
        self.assertIn("logic 5", reviewer.prompts[1])

    def test_second_editor_must_pass_too(self):
        result = sr.review(SAMPLE, ask=FakeReviewer(_scores()),
                           second=lambda p: _scores(comedy=6))
        self.assertEqual(result["scores"]["comedy"], 6)
        self.assertEqual(result["chatgpt_scores"]["comedy"], 6)
        self.assertEqual(result["verdict"], "fail")
        self.assertTrue(any(n.startswith("(second editor)") for n in result["overall_notes"]))

    def test_second_editor_down_leaves_the_panel_verdict(self):
        result = sr.review(SAMPLE, ask=FakeReviewer(_scores()), second=lambda p: None)
        self.assertEqual(result["verdict"], "pass")
        self.assertNotIn("chatgpt_scores", result)

    def test_chatgpt_reply_without_every_score_is_skipped(self):
        reply = json.dumps({"scores": {"hook": 9}, "scene_notes": [], "overall_notes": []})
        self.assertIsNone(sr.chatgpt_review("p", "s", ask=lambda m, s: reply))
        good = json.dumps(_scores())
        self.assertEqual(sr.chatgpt_review("p", "s", ask=lambda m, s: "Sure!\n" + good)["scores"]["hook"], 8)

    def test_outline_is_judged_on_outline_criteria(self):
        reviewer = FakeReviewer(_scores())
        sr.review(SAMPLE, ask=reviewer, kind="outline")
        self.assertIn("stated only in 'because'", reviewer.prompts[0])
        self.assertIn("escalates or changes", reviewer.prompts[0])
        reviewer = FakeReviewer(_scores())
        sr.review(SAMPLE, ask=reviewer)
        self.assertNotIn("stated only in 'because'", reviewer.prompts[0])

    def test_editor_scores_whether_each_scene_can_be_filmed(self):
        self.assertIn("filmable", sr.CRITERIA)
        self.assertIn("filmable", sr.OUTLINE_CRITERIA)
        self.assertIn("no prop hand-offs", sr.build_prompt(SAMPLE))

    def test_editor_knows_each_characters_age(self):
        self.assertIn("Viv: protagonist child (6-year-old boy)", sr.build_prompt(SAMPLE))


class TestResume(unittest.TestCase):
    def test_saved_review_of_this_exact_script_is_reused(self):
        import tempfile
        d = Path(tempfile.mkdtemp())
        result = sr.review(SAMPLE, ask=FakeReviewer(_scores(song_sync=6)))
        sr.save_review(d, SAMPLE, result, [])
        first = sr.saved_review(d, SAMPLE)
        self.assertEqual(first["scores"]["song_sync"], 6)
        changed = copy.deepcopy(SAMPLE)
        changed["title"] = "Other"
        self.assertIsNone(sr.saved_review(d, changed), "a changed script is reviewed again")
        with mock.patch.object(sr, "SCRIPT_RULES", sr.SCRIPT_RULES + "- new rule\n"):
            self.assertIsNone(sr.saved_review(d, SAMPLE), "a changed editor reviews it again")
        reviewer = FakeReviewer(_scores())
        revise = mock.Mock(side_effect=lambda e, s, n: copy.deepcopy(s))
        script, out, history = sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer, first=first)
        self.assertEqual(len(reviewer.prompts), 1, "the saved review is not repeated")
        self.assertIn("song_sync 6/10", revise.call_args[0][2])
        self.assertEqual(out["verdict"], "pass")


class TestEditorKnowsTheRules(unittest.TestCase):
    def test_editor_is_told_the_rules_the_code_enforces(self):
        p = sr.build_prompt(SAMPLE)
        self.assertIn("never ask for a fix that breaks one", p)
        self.assertIn("Only scenes with purpose 'song' carry lyrics", p)
        self.assertIn("At most 3 characters on screen", p)
        self.assertIn("22 words or fewer", sr.build_prompt(SAMPLE, kind="outline"))

    def test_rules_named_to_the_editor_match_the_code(self):
        import outline
        import story_lint
        self.assertEqual(story_lint.MAX_DIALOGUE_WORDS, 22)
        self.assertEqual(story_lint.MAX_HOOK_DIALOGUE_WORDS, 12)
        self.assertEqual((outline.MAX_BEAT_WORDS, outline.MAX_BEAT_COMMAS, outline.MAX_RUNNING_GAGS),
                         (22, 2, 3))
        self.assertEqual((outline.MIN_BEATS, outline.MAX_BEATS), (10, 13))


class TestEditorWritesTheFix(unittest.TestCase):
    """One call per round: the editor scores and returns its corrected version."""

    def test_failing_review_carries_the_fix_and_no_separate_rewrite_runs(self):
        fixed_scene = copy.deepcopy(SAMPLE["scenes"][0])
        fixed_scene["action"] = "A giant bubble pops over Viv and Zoom-Bot with a splash of sparkles."
        weak = {**_scores(hook=5), "fixed": {"changed_scenes": [fixed_scene]}}
        reviewer = FakeReviewer(weak, _scores())
        revise = mock.Mock()
        import creative_director as cd
        script, result, history = sr.review_and_revise(
            "ep900", SAMPLE, revise, ask=reviewer, fix_schema=cd.PATCH_SCHEMA, apply_fix=cd.apply_patch)
        revise.assert_not_called()
        self.assertEqual(script["scenes"][0]["action"], fixed_scene["action"])
        self.assertEqual(result["verdict"], "pass")
        self.assertIn("`fixed`", reviewer.prompts[0])
        self.assertEqual(len(reviewer.prompts), 2, "review, then one re-review of the fix")

    def test_without_a_fix_the_writer_still_rewrites(self):
        reviewer = FakeReviewer(_scores(hook=5), _scores())
        revise = mock.Mock(side_effect=lambda e, s, n: copy.deepcopy(s))
        import creative_director as cd
        sr.review_and_revise("ep900", SAMPLE, revise, ask=reviewer,
                             fix_schema=cd.PATCH_SCHEMA, apply_fix=cd.apply_patch)
        revise.assert_called_once()

    def test_fix_is_only_asked_for_when_wired(self):
        reviewer = FakeReviewer(_scores())
        sr.review(SAMPLE, ask=reviewer)
        self.assertNotIn("`fixed`", reviewer.prompts[0])


if __name__ == "__main__":
    unittest.main()

class TestRejectedFixIsNeverReused(unittest.TestCase):
    """ep007: the editor's own fix broke a flow rule, was rejected, and the loop applied the SAME fix on every
    later round (notes ignored), so scores never changed."""

    def test_a_rejected_editor_fix_is_replaced_by_a_rewrite_with_the_flow_errors(self):
        failing = _scores(hook=4)
        failing["fixed"] = {"title": "editor fix"}
        reviewer = FakeReviewer(failing, _scores())
        applied = []

        def apply_fix(script, fixed):
            applied.append(fixed)
            out = copy.deepcopy(script)
            out["title"] = fixed["title"]
            return out
        calls = []

        def check(candidate):
            calls.append(candidate["title"])
            return {"errors": ["scene 10 drops Blobbies from outline beat 10"] if candidate["title"] == "editor fix"
                    else [], "warnings": []}
        fixed_by_writer = copy.deepcopy(SAMPLE)
        fixed_by_writer["title"] = "writer fix"
        revise = mock.Mock(side_effect=lambda e, sc, notes: copy.deepcopy(sc) if "Fix ONLY" in notes else fixed_by_writer)
        script, result, history = sr.review_and_revise(
            "ep900", SAMPLE, revise, ask=reviewer, max_revisions=3, check=check, fix_schema={"type": "object"}, apply_fix=apply_fix)
        self.assertEqual(len(applied), 1, "the rejected editor fix is applied once, never again")
        self.assertEqual(script["title"], "writer fix")
        self.assertIn("drops Blobbies", revise.call_args[0][2])
        self.assertEqual(result["verdict"], "pass")

    def test_dropped_outline_cast_is_restored_in_code(self):
        import outline
        script = {"scenes": [{"id": 1, "characters": ["Viv"]}, {"id": 2, "characters": ["Mom", "Viv"]}]}
        beats = {"beats": [{"who": ["Viv", "Flamewelp"]}, {"who": ["Mom", "Viv"]}]}
        fixed = outline.restore_cast(script, beats)
        self.assertEqual(fixed["scenes"][0]["characters"], ["Viv", "Flamewelp"])
        self.assertEqual(fixed["scenes"][1]["characters"], ["Mom", "Viv"])
        self.assertEqual(outline.follows({**fixed, "scenes": [dict(s, purpose="x") for s in fixed["scenes"]]},
                                         {"beats": [dict(b, purpose="x") for b in beats["beats"]]}), [])
        self.assertEqual(script["scenes"][0]["characters"], ["Viv"], "the input is not modified")

