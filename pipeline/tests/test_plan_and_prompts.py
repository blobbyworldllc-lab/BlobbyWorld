"""Plan first, then screenplay, then prompts Muse can render (outline.py,
prompt_qa.py, muse_capabilities.py)."""

import copy
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import muse_capabilities as mc  # noqa: E402
import outline  # noqa: E402
import prompt_qa  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"


class TmpCaps(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="plan_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(mc, "FILE", self.tmp / "caps.json")
        p.start()
        self.addCleanup(p.stop)


def good_outline():
    s = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {"title": s["title"], "logline": s["logline"], "story": s["story"],
            "song_hook": "Pop pop bubbles", "cold_open_beat": 5,
            "running_gags": ["the bubble machine", "Zoom-Bot slurping"],
            "beats": [{"n": sc["id"], "purpose": sc["purpose"], "what_happens": sc["action"],
                       "who": sc["characters"], "where": sc["location"], "because": "after the last beat"}
                      for sc in s["scenes"]] + [
                {"n": 10, "purpose": "celebration", "what_happens": "Everyone takes a bow.",
                 "who": ["Viv", "Mom"], "where": "living room", "because": "the bubbles are gone"}]}


class TestMuseCapabilities(TmpCaps):
    def test_report_is_merged_and_counted(self):
        self.assertTrue(mc.due())
        mc.ingest({"capabilities": {"easy": ["big jumps and waves"],
                                    "hard": [{"what": "pouring liquids", "avoid_phrases": ["pours"],
                                              "instead": "hold the full cup up"}]}})
        mc.ingest({"capabilities": {"hard": [{"what": "Pouring liquids!", "avoid_phrases": ["splash"]}]}})
        data = mc.load()
        self.assertEqual(data["easy"], ["big jumps and waves"])
        self.assertEqual(len(data["hard"]), 1)
        self.assertEqual(data["hard"][0]["seen"], 2)
        self.assertEqual(data["hard"][0]["avoid_phrases"], ["pours", "splash"])
        self.assertFalse(mc.due())
        self.assertTrue(mc.due(now=datetime.now(timezone.utc) + timedelta(days=mc.REFRESH_DAYS + 1)))

    def test_muse_rejections_are_recorded(self):
        mc.record_issues(["Flamewelp: wings missing", "Flamewelp: wings missing"])
        self.assertEqual(mc.load()["hard"][0]["seen"], 2)
        self.assertIn("wings missing", mc.text_block())

    def test_matches_whole_words(self):
        mc.ingest({"capabilities": {"hard": [{"what": "liquids", "avoid_phrases": ["pours"]}]}})
        self.assertTrue(mc.matches("Mom pours the juice"))
        self.assertFalse(mc.matches("It downpours outside"))

    def test_a_negated_mention_is_not_a_request(self):
        mc.ingest({"capabilities": {"hard": [{"what": "text and letters", "avoid_phrases": ["letters"]}]}})
        self.assertFalse(mc.matches("Viv and Flamewelp brush at the sink. No letters or text appear."))
        self.assertFalse(mc.matches("Shown without letters on the wall"))
        self.assertTrue(mc.matches("Big glowing letters float up. No clones."))
        self.assertTrue(mc.matches("Letters spell the word; nothing else"))

    def test_writer_and_job_carry_it(self):
        import creative_director
        import muse_bridge
        mc.ingest({"capabilities": {"easy": ["big jumps"], "hard": [{"what": "text on signs",
                                                                     "avoid_phrases": ["sign"]}]}})
        self.assertIn("text on signs", creative_director.build_system_prompt())
        beat = {"beat_id": "ep990_beat_01", "episode_id": "ep990", "characters": ["Viv"],
                "prompt": "p", "kling_prompt": "p"}
        self.assertNotIn("capability_request", muse_bridge.build_job(beat, [], None, 1))
        with mock.patch.object(mc, "due", return_value=True):
            self.assertIn("capability_request", muse_bridge.build_job(beat, [], None, 1))


class TestOutlineLint(TmpCaps):
    def test_good_outline_passes(self):
        self.assertEqual(outline.outline_lint(good_outline())["errors"], [])

    def test_rules(self):
        cases = {
            "beats; plan": lambda o: o.update(beats=o["beats"][:5]),
            "opens slowly": lambda o: o["beats"][0].update(what_happens="Viv wakes up in bed."),
            "not a bible character": lambda o: o["beats"][2]["who"].append("Grumplesnort"),
            "villain": lambda o: o["beats"][3].update(what_happens="A villain steals the machine."),
            "no 'because'": lambda o: o["beats"][4].update(because=""),
            "give away the ending": lambda o: o.update(cold_open_beat=10),
            "goes backwards": lambda o: o["beats"][2].update(purpose="celebration"),
            "too busy": lambda o: o["beats"][3].update(
                what_happens="Zoom-Bot zooms in, then slurps bubbles, spins, bumps the sofa and beeps."),
            "running gags": lambda o: o.update(running_gags=["a", "b", "c", "d"]),
        }
        for why, change in cases.items():
            with self.subTest(why):
                o = good_outline()
                change(o)
                self.assertTrue(any(why in e for e in outline.outline_lint(o)["errors"]),
                                outline.outline_lint(o)["errors"])

    def test_muse_hard_phrase_blocks_the_plan(self):
        mc.ingest({"capabilities": {"hard": [{"what": "machines spraying foam", "avoid_phrases": ["bubble machine"],
                                              "instead": "Astrid blows the bubbles"}]}})
        errors = outline.outline_lint(good_outline())["errors"]
        self.assertTrue(any("Muse renders this badly" in e and "Astrid blows" in e for e in errors), errors)

    def test_screenplay_must_follow_outline(self):
        script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        o = good_outline()
        o["beats"] = o["beats"][:len(script["scenes"])]
        self.assertEqual(outline.follows(script, o), [])
        moved = copy.deepcopy(script)
        moved["scenes"][1]["purpose"] = "problem"
        self.assertTrue(outline.follows(moved, o))
        self.assertTrue(outline.follows({"scenes": script["scenes"][:4]}, o))


class TestPromptQA(TmpCaps):
    def beat(self, action, end="Viv smiles, holding still.", chars=("Viv",)):
        return {"beat_id": "ep990_beat_01", "characters": list(chars), "action": action,
                "end_state": end, "prompt": f"ACTION: {action}\nEND ON: {end}"}

    def test_clean_beat(self):
        self.assertEqual(prompt_qa.code_check(self.beat("Viv jumps on the rug and laughs."))[0], [])

    def test_render_risks_are_errors(self):
        for action, risk in [("Zoom-Bot lights up the letters C-A-K-E.", "text_on_screen"),
                             ("Ten balloons float up.", "counting"),
                             ("The crowd cheers for Viv.", "crowd"),
                             ("Flamewelp turns into a giant bubble.", "morph"),
                             ("The camera does a 360 around Viv.", "camera"),
                             ("A green puff rises from under the blanket.", "puff_from_blanket"),
                             ("Viv stands beside the bed asleep.", "standing_sleep"),
                             ("Flamewelp is asleep holding a toothbrush.", "holding_toothbrush_sleep"),
                             ("Viv brushes Flamewelp's teeth.", "cross_brushing")]:
            with self.subTest(risk):
                errors, _ = prompt_qa.code_check(self.beat(action))
                self.assertTrue(any(e.startswith(risk) for e in errors), errors)

    def test_chained_camera_and_written_words_in_the_set_are_errors(self):
        # Ep007: every camera line chained 3-4 moves and the set had "a banner
        # reading SLEEP"; the rewrites couldn't touch either, so 13/13 failed.
        b = self.beat("Viv jumps on the rug.")
        b["camera"] = "Close-up on the tooth, then a fast pull-back to the beds."
        b["location"] = "Cozy bedroom under an unlit banner reading SLEEP"
        errors, _ = prompt_qa.code_check(b)
        self.assertTrue(any(e.startswith("camera (") for e in errors), errors)
        self.assertTrue(any(e.startswith("text_on_screen in location") for e in errors), errors)
        b["camera"], b["location"] = "Slow push-in.", "Cozy bedroom with a row of tiny beds"
        self.assertEqual(prompt_qa.code_check(b)[0], [])

    def test_render_checks_run_on_the_screenplay_before_any_prompt(self):
        script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        script["scenes"][0]["camera"] = "Close-up on the tooth, then a fast pull-back"
        script["scenes"][2]["location"] = "sunny living room under a banner reading HOME"
        errs = prompt_qa.script_render_errors(script)
        self.assertTrue(any(e.startswith("scene 1: camera") for e in errs), errs)
        self.assertTrue(any(e.startswith("scene 3: text_on_screen in location") for e in errs), errs)

    def test_prompt_template_says_hold_once_and_no_lip_sync(self):
        import timeline_parser
        script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        script["scenes"][0]["end_state"] = "Viv laughs by the bubble; hold still"
        beats = timeline_parser.build_beats("ep990", script)
        end = [l for l in beats[0]["prompt"].split("\n") if l.startswith("END ON")][0]
        self.assertEqual(end.lower().count("hold"), 1, end)
        song = [b for b in beats if b.get("lyrics")][0]["prompt"]
        self.assertIn("No lip-sync", song)

    def test_soft_risks_are_warnings(self):
        _, w = prompt_qa.code_check(self.beat("He hands Mom the cup.", end="Mom is running away.",
                                              chars=("Viv", "Mom")))
        self.assertTrue(any(x.startswith("pronoun") for x in w), w)
        self.assertTrue(any(x.startswith("end pose still moving") for x in w), w)

    def test_muse_reported_phrase_is_an_error(self):
        mc.ingest({"capabilities": {"hard": [{"what": "liquids", "avoid_phrases": ["pours"]}]}})
        errors, _ = prompt_qa.code_check(self.beat("Mom pours the juice."))
        self.assertTrue(any(e.startswith("muse_hard") for e in errors), errors)

    def _episode(self):
        import story_review
        import timeline_parser
        ep = self.tmp / "episodes" / "ep990"
        ep.mkdir(parents=True)
        script = json.loads(FIXTURE.read_text(encoding="utf-8"))
        (ep / "master_script.json").write_text(json.dumps(script))
        beats = timeline_parser.build_beats("ep990", script)
        (ep / "beats.json").write_text(json.dumps(beats))
        story_review.save_review(ep, script, {"verdict": "pass", "scores": {}}, [])
        return ep, beats

    def _critic(self, low_first=None, rewrite=""):
        """A stand-in shot supervisor: rewrites beats with code errors (as the real
        prompt tells it to) and, on the first call, marks `low_first` weak."""
        calls = []

        def ask(prompt, schema, **kw):
            calls.append(prompt)
            out = []
            for section in prompt.split("=== ")[1:]:
                bid = section.split(" ", 1)[0]
                has_errors = "code errors (must be rewritten): none" not in section
                low = (low_first == bid and len(calls) == 1) or has_errors
                fix = rewrite if low_first == bid else "Viv and Zoom-Bot watch three big bubbles float by."
                out.append({"beat_id": bid, **{k: (5 if low else 9) for k in prompt_qa.CRITERIA},
                            "problems": ["needs a simpler shot"] if low else [],
                            "rewrite_action": fix if low else "",
                            "rewrite_end_state": "Viv and Zoom-Bot smile, holding still." if has_errors else ""})
            return {"beats": out}
        return ask, calls, []

    def test_passes_and_locks_the_prompts(self):
        ep, beats = self._episode()
        ask, calls, _ = self._critic()
        result = prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes", ask=ask)
        self.assertEqual(result["verdict"], "pass")
        prompt_qa.require_passed(ep, json.loads((ep / "beats.json").read_text()))
        changed = json.loads((ep / "beats.json").read_text())
        changed[0]["prompt"] += " and also a rocket"
        with self.assertRaises(prompt_qa.PromptQAFailed):
            prompt_qa.require_passed(ep, changed)

    @mock.patch.dict(prompt_qa.CONFIG["qa"], {"prompt_critic_mode": "gate"})
    def test_rewrite_that_breaks_a_flow_rule_is_undone_for_that_shot_only(self):
        # Ep007: one 3-sentence rewrite of scene 13 failed the whole prompt QA.
        ep, beats = self._episode()
        original = beats[3]["prompt"]
        calls = []

        def ask(prompt, schema, **kw):  # beat 4: an over-long rewrite first, fine after
            calls.append(prompt)
            out = []
            for section in prompt.split("=== ")[1:]:
                bid = section.split(" ", 1)[0]
                errors = "code errors (must be rewritten): none" not in section
                weak = len(calls) == 1 and bid == "ep990_beat_04"
                fix = ("Zoom-Bot zooms. Zoom-Bot slurps. Zoom-Bot spins." if weak else
                       "Viv and Zoom-Bot watch three big bubbles float by." if errors else "")
                out.append({"beat_id": bid, **{k: (5 if weak or errors else 9) for k in prompt_qa.CRITERIA},
                            "problems": [], "rewrite_action": fix,
                            "rewrite_end_state": "Viv and Zoom-Bot smile, holding still." if errors else ""})
            return {"beats": out}
        result = prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes", ask=ask)
        self.assertEqual(result["verdict"], "pass")
        self.assertIn("your last rewrite was thrown away (too much happens", calls[1])
        new = {b["beat_id"]: b for b in json.loads((ep / "beats.json").read_text())}
        self.assertEqual(new["ep990_beat_04"]["prompt"], original)

    @mock.patch.dict(prompt_qa.CONFIG["qa"], {"prompt_critic_mode": "gate"})
    def test_critic_sees_its_own_notes_from_last_round(self):
        ep, beats = self._episode()
        ask, calls, _ = self._critic(low_first="ep990_beat_04",
                                     rewrite="Zoom-Bot zooms in circles slurping bubbles.")
        prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes", ask=ask)
        self.assertNotIn("your notes last round", calls[0])
        self.assertIn("your notes last round (scores visual_clarity 5", calls[1])
        self.assertIn("needs a simpler shot", calls[1])
        self.assertIn("each starts from the previous shot's END ON", calls[0])

    @mock.patch.dict(prompt_qa.CONFIG["qa"], {"prompt_critic_mode": "gate"})
    def test_weak_prompt_is_rewritten_then_passes(self):
        ep, beats = self._episode()
        ask, calls, _ = self._critic(low_first="ep990_beat_04",
                                     rewrite="Zoom-Bot zooms in circles slurping bubbles.")
        result = prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes", ask=ask)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(len(calls), 2)
        self.assertIn("counting ('dozens of')", calls[0], "code errors go to the critic")
        new = {b["beat_id"]: b for b in json.loads((ep / "beats.json").read_text())}
        self.assertIn("Zoom-Bot zooms in circles slurping bubbles", new["ep990_beat_04"]["prompt"])
        script = json.loads((ep / "master_script.json").read_text())
        self.assertNotIn("Zoom-Bot zooms in circles slurping bubbles.", script["scenes"][3]["action"],
                         "the approved script itself is never changed")

    def test_default_mode_is_code_first_and_a_clean_episode_needs_no_model_call(self):
        ep, beats = self._episode()
        for b in beats:                       # a script with no render risks at all
            b["prompt"] = "ACTION: Viv waves.\nEND ON: Viv smiles, holding still."
            b["action"], b["end_state"] = "Viv waves.", "Viv smiles, holding still."
        (ep / "beats.json").write_text(json.dumps(beats))
        calls = []
        result = prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes",
                               ask=lambda *a, **k: calls.append(1) or {"beats": []})
        self.assertEqual((result["verdict"], calls), ("pass", []))
        self.assertEqual(prompt_qa.critic_mode(), "errors_only")

    def test_the_critic_only_sees_shots_with_a_code_error_and_low_scores_alone_do_not_block(self):
        ep, beats = self._episode()
        seen = []

        def ask(prompt, schema, **kw):
            sections = [x.split(" ", 1)[0] for x in prompt.split("=== ")[1:]]
            seen.append(sections)
            return {"beats": [{"beat_id": bid, **{k: 3 for k in prompt_qa.CRITERIA}, "problems": ["meh"],
                               "rewrite_action": "Viv and Zoom-Bot watch three big bubbles float by.",
                               "rewrite_end_state": "Viv and Zoom-Bot smile, holding still."} for bid in sections]}
        result = prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes", ask=ask)
        self.assertEqual(result["verdict"], "pass", "a 3/10 critic score on a code-clean shot does not block")
        coded = {b["beat_id"] for b in beats if prompt_qa.code_check(b)[0]}
        self.assertTrue(coded and all(set(x) <= coded for x in seen), (seen, coded))


    def test_unsafe_prompt_blocks_muse(self):
        ep, beats = self._episode()

        def ask(prompt, schema, **kw):
            return {"beats": [{"beat_id": b["beat_id"], **{k: 4 for k in prompt_qa.CRITERIA},
                               "problems": ["unrenderable"], "rewrite_action": "", "rewrite_end_state": ""}
                              for b in beats]}
        with self.assertRaises(prompt_qa.PromptQAFailed):
            prompt_qa.run("ep990", episodes_dir=self.tmp / "episodes", ask=ask)
        self.assertEqual(json.loads((ep / "prompt_qa.json").read_text())["verdict"], "fail")
        with self.assertRaises(prompt_qa.PromptQAFailed):
            prompt_qa.require_passed(ep, beats)


class TestTightRewrites(unittest.TestCase):
    def test_overstuffed_beat_keeps_its_previous_version(self):
        old = good_outline()
        new = copy.deepcopy(old)
        new["beats"][1]["what_happens"] = ("Viv runs in, grabs the brush, waves it, laughs, and then "
                                           "spins around the room twice before he trips on a pillow.")
        new["beats"][2]["what_happens"] = "Flamewelp hides under the blanket."
        kept = outline.keep_tight_beats(new, old)
        self.assertEqual(kept["beats"][1], old["beats"][1], "the busy beat is reverted")
        self.assertEqual(kept["beats"][2]["what_happens"], "Flamewelp hides under the blanket.",
                         "a tight fix is kept")


if __name__ == "__main__":
    unittest.main()


class TestGivenDraft(TmpCaps):
    def test_a_given_draft_gets_the_same_checks_and_review(self):
        reviews = []

        def ask(prompt, schema, **kw):
            reviews.append(prompt)
            return {"scores": {k: 8 for k in __import__("story_review").CRITERIA}, "scene_notes": [],
                    "overall_notes": [], "strongest_moment": "x"}
        o = outline.plan("ep991", "idea", episodes_dir=self.tmp / "episodes", ask=ask, draft=good_outline(),
                         revise=lambda e, d, n: d)
        self.assertEqual(o["title"], good_outline()["title"])
        self.assertEqual(len(reviews), 1, "the editor still judges a given draft")
        self.assertIn("STORY OUTLINE", reviews[0])
        outline.require_passed(self.tmp / "episodes" / "ep991")

    def test_a_given_draft_that_breaks_rules_is_not_passed(self):
        bad = good_outline()
        bad["beats"][0]["what_happens"] = "Viv wakes up in bed and waves."
        fix_attempts = []

        def ask(prompt, schema, **kw):  # the rule-fix pass can't repair it
            fix_attempts.append(kw.get("model"))
            return bad
        with self.assertRaises(outline.OutlineNotPassed):
            outline.plan("ep992", "idea", episodes_dir=self.tmp / "episodes", draft=bad, ask=ask,
                         revise=lambda e, d, n: d)
        self.assertEqual(len(fix_attempts), 2, "two rule-fix passes, then it stops")
        with self.assertRaises(outline.OutlineNotPassed):
            outline.require_passed(self.tmp / "episodes" / "ep992")


class TestFixCamera(unittest.TestCase):
    def test_chained_camera_is_collapsed_in_code(self):
        import prompt_qa
        script = {"scenes": [{"id": 1, "camera": "Slow pan following Viv's loop around the bed."},
                             {"id": 2, "camera": "Slow push-in, then pan left."},
                             {"id": 3, "camera": "Hold steady."}]}
        fixed = prompt_qa.fix_camera(script)
        self.assertEqual([s["camera"] for s in fixed["scenes"]], ["Slow pan.", "Slow push-in.", "Hold steady."])
        self.assertEqual(prompt_qa.script_render_errors(fixed), [])
        self.assertEqual(script["scenes"][0]["camera"], "Slow pan following Viv's loop around the bed.")


class TestDespell(unittest.TestCase):
    def test_spelled_lyrics_reach_muse_as_plain_words(self):
        import timeline_parser
        self.assertEqual(timeline_parser.despell("B-R-U-S-H, brush, brush, brush!"), "brush, brush, brush, brush!")
        self.assertEqual(timeline_parser.despell("Count to ten, T-E-E-T-H, teeth!"), "Count to ten, teeth, teeth!")
        self.assertEqual(timeline_parser.despell("Up and down, up and down!"), "Up and down, up and down!")
        self.assertEqual(timeline_parser.despell("A well-known x-ray"), "A well-known x-ray")
