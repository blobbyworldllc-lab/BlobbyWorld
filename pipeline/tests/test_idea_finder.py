"""idea_finder.py: evidence-gated episode ideas."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import idea_finder as idf  # noqa: E402
import story_lint  # noqa: E402

GOOD = {"title": "Brush Your Teeth, Flamewelp!", "idea": "Flamewelp won't brush; stinky smoke wilts the flowers.",
        "lead": "Flamewelp", "category": "daily routine", "themes": ["teeth", "brushing"],
        "new_characters": [], "playable_move": "brush up and down", "first_3_seconds": "a yawn of green smoke",
        "queued_index": 0}


def cand(**kw):
    return {**GOOD, **kw}


class TestGate(unittest.TestCase):
    recent = {"race", "vehicles", "robot vacuum"}

    def test_good_idea_passes(self):
        self.assertEqual(idf.gate(cand(), self.recent), [])

    def test_hard_rules(self):
        cases = {
            "not a bible character": cand(lead="Grumplesnort"),
            "adds characters": cand(new_characters=["Dino Dan"]),
            "not one parents search for": cand(category="other"),
            "doesn't name the lead": cand(title="The Stinky Smoke Song!"),
            "brand name": cand(idea="A Roomba race to the dentist"),
            "villain": cand(idea="A villain steals the toothbrush"),
            "repeats recent themes": cand(themes=["race", "teeth"]),
        }
        for why, c in cases.items():
            with self.subTest(why):
                self.assertTrue(any(why in p for p in idf.gate(c, self.recent)), idf.gate(c, self.recent))


class TestFind(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ideas_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.learn = self.tmp / "learn.json"
        self.learn.write_text(json.dumps({"what_holds_viewers": ["Bugs lesson: 465 views vs 13-59"],
                                          "next_episode_ideas": [{"idea": "Brush teeth idea", "why": "x"}]}))
        for p in (mock.patch.object(idf, "LEARNINGS", self.learn),
                  mock.patch.object(idf, "LOG", self.tmp / "log.json")):
            p.start()
            self.addCleanup(p.stop)

    def _ask(self, candidates, scores):
        prompts = []

        def ask(prompt, schema, **kw):
            prompts.append(prompt)
            return {"candidates": candidates} if "candidates" in schema["properties"] else {"scores": scores}
        return ask, prompts

    @staticmethod
    def _score(i, low=8, **over):
        return {"index": i, **{k: low for k in idf.CRITERIA}, **over, "evidence": "465 vs 13-59 views"}

    def test_picks_best_passing_idea_and_logs_everything(self):
        cands = [cand(title="Race Day, Turbo!", lead="Turbo", themes=["race"], queued_index=-1),
                 cand(), cand(title="Share the Bubbles, Astrid!", lead="Astrid", themes=["sharing"], queued_index=-1)]
        ask, prompts = self._ask(cands, [self._score(1, 9), self._score(2, 8)])
        pick = idf.find(ask=ask, log=self.tmp / "log.json")
        self.assertEqual(pick["title"], "Brush Your Teeth, Flamewelp!")
        self.assertIn("465 views", prompts[0])               # real numbers go into the ask
        self.assertIn("Do not invent statistics", prompts[0])
        self.assertNotIn("0. Race Day", prompts[1])           # gated ideas are never scored
        log = json.loads((self.tmp / "log.json").read_text())
        self.assertIn("repeats recent themes", " ".join(log[-1]["candidates"][0]["gate"]))

    def test_any_score_below_7_fails(self):
        ask, _ = self._ask([cand()], [self._score(0, 9, playable=6)])
        with self.assertRaises(RuntimeError):
            idf.find(ask=ask, log=self.tmp / "log.json")

    def test_record_pick_dequeues_and_saves_with_episode(self):
        pick = {**cand(), "queued_idea": "Brush teeth idea", "scores": {}}
        idf.record_pick("ep970", pick, episodes_dir=self.tmp)
        self.assertEqual(json.loads((self.tmp / "ep970" / "idea.json").read_text())["title"], pick["title"])
        learn = json.loads(self.learn.read_text())
        self.assertEqual(learn["next_episode_ideas"], [])
        self.assertIn("Brush teeth idea", learn["used_ideas"])

    def test_register_published_adds_themes_once(self):
        reg = self.tmp / "reg.json"
        reg.write_text(json.dumps({"episodes": []}))
        (self.tmp / "ep970").mkdir()
        (self.tmp / "ep970" / "idea.json").write_text(json.dumps(cand()))
        for _ in range(2):
            idf.register_published("ep970", "Brush Your Teeth, Flamewelp!", "abc123", registry=reg,
                                   episodes_dir=self.tmp)
        eps = json.loads(reg.read_text())["episodes"]
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0]["themes"], ["teeth", "brushing"])


class TestScriptHardLimits(unittest.TestCase):
    def setUp(self):
        self.script = json.loads((Path(__file__).parent / "fixtures" / "sample_master_script.json").read_text())
        self.muse = {"clip_seconds_min": 8, "clip_seconds_max": 12}

    def errors(self):
        return story_lint.lint(self.script, self.muse)["errors"]

    def test_sample_is_clean(self):
        self.assertEqual(self.errors(), [])

    def test_slow_open_fails(self):
        self.script["scenes"][0]["action"] = "Viv wakes up and waves at the camera."
        self.assertTrue(any("opens slowly" in e for e in self.errors()))

    def test_lecture_fails(self):
        self.script["scenes"][2]["dialogue"] = [{"speaker": "Zoom-Bot", "line": " ".join(["word"] * 25)}]
        self.assertTrue(any("words of dialogue" in e for e in self.errors()))

    def test_spelling_drill_outside_song_fails(self):
        self.script["scenes"][2]["dialogue"] = [{"speaker": "Zoom-Bot", "line": "Let's spell it: B-U-B-B-L-E!"}]
        self.assertTrue(any("spelling drill" in e for e in self.errors()))

    def test_villain_fails(self):
        self.script["scenes"][3]["action"] = "A villain steals the bubble machine."
        self.assertTrue(any("villain" in e for e in self.errors()))


if __name__ == "__main__":
    unittest.main()


class TestTypedIdea(unittest.TestCase):
    """--idea "..." gets the same gate as --idea auto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="typed_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _ask(self, cand_, low=8):
        def ask(prompt, schema, **kw):
            if "candidates" in schema["properties"]:
                return {"candidates": [cand_]}
            return {"scores": [{"index": 0, **{k: low for k in idf.CRITERIA}, "evidence": "465 views"}]}
        return ask

    def test_good_typed_idea_passes(self):
        out = idf.check_idea("Brush your teeth Flamewelp", ask=self._ask(cand()), log=self.tmp / "l.json")
        self.assertEqual(out["title"], "Brush Your Teeth, Flamewelp!")

    def test_repeat_theme_typed_idea_is_rejected(self):
        race = cand(title="Speedway Rescue, Turbo!", lead="Turbo", themes=["race", "vehicles"])
        with self.assertRaises(RuntimeError) as e:
            idf.check_idea("Zoom-Bot and Viv's Speedway Rescue", ask=self._ask(race), log=self.tmp / "l.json")
        self.assertIn("repeats recent themes", str(e.exception))

    def test_low_score_typed_idea_is_rejected(self):
        with self.assertRaises(RuntimeError) as e:
            idf.check_idea("x", ask=self._ask(cand(), low=5), log=self.tmp / "l.json")
        self.assertIn("5/10", str(e.exception))


class TestDataFilesHoldEvidence(unittest.TestCase):
    """CI fails if anyone (person or AI) commits lessons or episode facts
    without the numbers behind them."""

    def test_every_lesson_quotes_a_number(self):
        learn = json.loads(idf.LEARNINGS.read_text(encoding="utf-8"))
        for key in ("what_holds_viewers", "what_loses_viewers", "title_thumbnail_lessons", "shorts_lessons"):
            for lesson in learn.get(key, []):
                self.assertRegex(lesson, r"\d", f"{key}: lesson with no number from the data: {lesson!r}")

    def test_registry_episodes_are_well_formed(self):
        reg = json.loads(idf.REGISTRY.read_text(encoding="utf-8"))
        for e in reg["episodes"]:
            # Real YouTube ids only: a test upload ("vid1", ep9xx) once leaked in here.
            self.assertRegex(e.get("video_id", ""), r"^[A-Za-z0-9_-]{11}$", e)
            self.assertNotRegex(str(e.get("episode", "")), r"^ep9\d\d$", e)
            self.assertTrue(e.get("title") and e.get("video_id"), e)
            self.assertTrue(e.get("views") is None or isinstance(e["views"], int), e)
            self.assertIsInstance(e.get("themes"), list, e)

    def test_contaminated_views_stay_flagged_and_reach_the_evidence(self):
        # The 465 views on 'Don't Kill Bugs, Herpet!' were friends-and-family
        # shares (owner, 2026-10-26); the flag must survive registry edits and
        # be shown to the idea model, or lessons get drawn from a fake hit.
        reg = json.loads(idf.REGISTRY.read_text(encoding="utf-8"))
        herpet = next(e for e in reg["episodes"] if e["video_id"] == "7bB7O49AiN4")
        self.assertIn("friends and relatives", herpet.get("views_note", ""), herpet)
        self.assertIn(herpet["views_note"], idf._evidence())
