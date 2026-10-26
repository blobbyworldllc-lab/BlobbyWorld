"""world_model.py: the reusable everyday-logic engine, with a fake reader."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import world_model as wm  # noqa: E402

K = wm.kb()


def ch(name, pose="standing", holding=()):
    return {"name": name, "pose": pose, "holding": list(holding)}


def st(place, *chars):
    return {"place": place, "characters": list(chars)}


def scene(i, start, end, activities=(), magic=(), reactions=()):
    return {"scene_id": i, "start": start, "end": end, "activities": list(activities), "magic": list(magic),
            "reactions": list(reactions)}


def reacts(cause_type, shown, who="Blobbies", cause="Flamewelp's stinky yawn"):
    return {"who": who, "cause_type": cause_type, "cause": cause, "shown": shown}


def brush(who="Viv", target="self", owner="Viv"):
    return {"who": who, "activity": "brush_teeth", "label": "brushing teeth", "target": target,
            "items_used": [{"item": "toothbrush", "owner": owner}]}


class TestCheck(unittest.TestCase):
    def test_a_correct_brushing_routine_passes(self):
        t = [scene(1, st("bathroom", ch("Viv", holding=["toothbrush"])), st("bathroom", ch("Viv", holding=["toothbrush"])),
                   [brush()])]
        self.assertEqual(wm.check(t, K), [])

    def test_brushing_in_the_bedroom_fails(self):
        s = st("bedroom", ch("Viv", holding=["toothbrush"]))
        errs = wm.check([scene(1, s, s, [brush()])], K)
        self.assertTrue(any("belongs in bathroom" in e for e in errs), errs)

    def test_brushing_without_a_brush_or_with_someone_elses(self):
        s = st("bathroom", ch("Viv"))
        errs = wm.check([scene(1, s, s, [{**brush(owner="Flamewelp"), "items_used": []}])], K)
        self.assertTrue(any("without a toothbrush" in e for e in errs), errs)
        s2 = st("bathroom", ch("Viv", holding=["toothbrush"]))
        errs = wm.check([scene(1, s2, s2, [brush(owner="Flamewelp")])], K)
        self.assertTrue(any("uses Flamewelp's toothbrush" in e for e in errs), errs)

    def test_brushing_another_characters_teeth_fails(self):
        s = st("bathroom", ch("Viv", holding=["toothbrush"]))
        errs = wm.check([scene(1, s, s, [brush(target="Flamewelp")])], K)
        self.assertTrue(any("does brushing teeth to Flamewelp" in e for e in errs), errs)

    def test_sleep_must_lie_down_with_empty_hands(self):
        sleep = {"who": "Viv", "activity": "sleep", "label": "sleeping", "target": "self", "items_used": []}
        s = st("bedroom", ch("Viv", "standing", ["toothbrush"]))
        errs = wm.check([scene(1, s, s, [sleep])], K)
        self.assertTrue(any("needs lying" in e for e in errs), errs)
        self.assertTrue(any("still holding toothbrush" in e for e in errs), errs)
        ok = st("bedroom", ch("Viv", "lying"))
        self.assertEqual(wm.check([scene(1, ok, ok, [sleep])], K), [])

    def test_held_items_cannot_change_between_scenes_unshown(self):
        a = scene(1, st("bathroom", ch("Viv", holding=["toothbrush"])), st("bathroom", ch("Viv", holding=["toothbrush"])))
        b = scene(2, st("bedroom", ch("Viv")), st("bedroom", ch("Viv", "lying")))
        errs = wm.check([a, b], K)
        self.assertTrue(any("put down or picked up" in e for e in errs), errs)

    def test_magic_needs_a_cause_a_safe_source_and_consistency(self):
        s = st("bedroom", ch("Flamewelp"))
        yawn = {"effect": "green puff", "cause": "Flamewelp yawns", "source": "mouth"}
        self.assertEqual(wm.check([scene(1, s, s, magic=[yawn])], K), [])
        rude = {"effect": "green puff", "cause": "none", "source": "his bottom"}
        errs = wm.check([scene(1, s, s, magic=[rude])], K)
        self.assertTrue(any("body noise" in e for e in errs), errs)
        causeless = {"effect": "floating beds", "cause": " ", "source": "sparkle"}
        self.assertTrue(any("no visible reason" in e for e in wm.check([scene(1, s, s, magic=[causeless])], K)))
        changed = {"effect": "green puff", "cause": "a sneeze", "source": "nose"}
        errs = wm.check([scene(1, s, s, magic=[yawn]), scene(2, s, s, magic=[changed])], K)
        self.assertTrue(any("same each time" in e for e in errs), errs)

    def test_a_bad_smell_needs_a_reaction_a_four_year_old_can_read(self):
        # ep007 scene 1: stinky breath, and the Blobbies just sat up smiling.
        s = st("bedroom", ch("Blobbies"))
        for bad in ("smile", "cheer", "calm", "not_shown"):
            errs = wm.check([scene(1, s, s, reactions=[reacts("bad_smell", bad)])], K)
            self.assertTrue(any("Blobbies" in e and "stinky" in e for e in errs), (bad, errs))
        for good in ("nose_pinch", "fan_air", "tumble_back", "gag_face", "wilt_flop"):
            self.assertEqual(wm.check([scene(1, s, s, reactions=[reacts("bad_smell", good)])], K), [], good)

    def test_reaction_cards_cover_every_cause_and_use_known_reactions(self):
        r = K["reactions"]
        for name, card in r["causes"].items():
            self.assertTrue(card["expected"], name)
            self.assertTrue(set(card["expected"]) <= set(r["reaction_types"]), name)
            self.assertTrue({"smile", "cheer", "calm", "not_shown"}.isdisjoint(card["expected"]), name)

    def test_a_playful_thing_is_not_a_yucky_mess(self):
        # ep007 scene 11: "a mountain of foam lands on Viv's head like a puffy hat" is a delight; the
        # reader must be told so, and a smile after a playful cause must not be flagged.
        item = wm.state_schema(K)["properties"]["scenes"]["items"]["properties"]["reactions"]["items"]
        self.assertIn("foam hat", item["properties"]["cause_type"]["description"])
        s = st("bathroom", ch("Viv"))
        self.assertEqual(wm.check([scene(1, s, s, reactions=[reacts("none_of_these", "smile")])], K), [])

    def test_the_reader_is_asked_for_reactions_and_the_reviewer_sees_the_rule(self):
        self.assertIn("reactions", wm.state_schema(K)["properties"]["scenes"]["items"]["required"])
        self.assertIn("Reactions:", wm.rules_text(K))

    def test_imagination_is_not_punished(self):
        s = st("bedroom", ch("Viv", "flying"), ch("Flamewelp", "flying"))
        beds = {"effect": "the beds float up", "cause": "Flamewelp's sparkly yawn", "source": "sparkle"}
        self.assertEqual(wm.check([scene(1, s, s, magic=[beds])], K), [])


class TestNewRoutinesAreLearnedNotCoded(unittest.TestCase):
    def test_unknown_activity_gets_a_card_saved_for_every_future_episode(self):
        tmp = Path(tempfile.mkdtemp())
        kpath = tmp / "commonsense.json"
        shutil.copy(wm.KB_FILE, kpath)
        s = st("kitchen", ch("Viv"))
        table = [scene(1, s, s, [{"who": "Viv", "activity": "other", "label": "making a sandwich",
                                  "everyday_routine": True, "target": "self", "items_used": []}])]
        card = {"id": "make_sandwich", "label": "making a sandwich", "places": ["kitchen"], "props": [],
                "poses": ["standing"], "owner": "own", "target": "self", "after_holding": "none_required"}
        added = wm.ensure_routines(table, kpath, ask=lambda p, schema: dict(card))
        self.assertEqual(added, ["make_sandwich"])
        self.assertIn("make_sandwich", json.loads(kpath.read_text())["activities"])

    def test_check_script_rereads_the_screenplay_once_the_card_exists(self):
        tmp = Path(tempfile.mkdtemp())
        kpath = tmp / "commonsense.json"
        shutil.copy(wm.KB_FILE, kpath)
        calls = []

        def ask(prompt, schema):
            calls.append(prompt[:30])
            if "describe the everyday activity" in prompt:
                return {"id": "make_sandwich", "label": "making a sandwich", "places": ["kitchen"], "props": [],
                        "poses": ["standing"], "owner": "own", "target": "self", "after_holding": "none_required"}
            ids = schema["properties"]["scenes"]["items"]["properties"]["activities"]["items"]["properties"]["activity"]["enum"]
            act = "make_sandwich" if "make_sandwich" in ids else "other"
            s = st("bedroom", ch("Viv"))
            return {"scenes": [scene(1, s, s, [{"who": "Viv", "activity": act, "label": "making a sandwich",
                                                "everyday_routine": True, "target": "self", "items_used": []}])]}
        r = wm.check_script({"scenes": [{"id": 1}]}, ask, kpath)
        self.assertEqual(len(calls), 3, "read, draft the card, read again with the card known")
        self.assertTrue(any("belongs in kitchen" in e for e in r["errors"]), r["errors"])

    def test_the_reviewer_prompt_carries_the_same_knowledge(self):
        text = wm.rules_text()
        self.assertIn("brushing teeth: in bathroom", text)
        self.assertIn("Magic:", text)


class TestNoJunkCardsAndFastRereads(unittest.TestCase):
    """ep007: 40 junk cards ('sneezing', 'waddles after viv') cost 269 s and forced waddling into a garden."""

    def test_movements_and_reactions_never_become_cards(self):
        s = st("bedroom", ch("Viv"))
        table = [scene(1, s, s, [{"who": "Viv", "activity": "other", "label": "sneezing",
                                  "everyday_routine": False, "target": "self", "items_used": []}])]
        self.assertEqual(wm.unknown_activities(table), {})
        tmp = Path(tempfile.mkdtemp())
        kpath = tmp / "commonsense.json"
        shutil.copy(wm.KB_FILE, kpath)
        self.assertEqual(wm.ensure_routines(table, kpath, ask=lambda p, sch: self.fail("no model call")), [])

    def test_at_most_a_few_cards_per_screenplay(self):
        s = st("kitchen", ch("Viv"))
        table = [scene(1, s, s, [{"who": "Viv", "activity": "other", "label": f"routine {i}", "everyday_routine": True,
                                  "target": "self", "items_used": []} for i in range(8)])]
        tmp = Path(tempfile.mkdtemp())
        kpath = tmp / "commonsense.json"
        shutil.copy(wm.KB_FILE, kpath)
        n = []

        def ask(prompt, schema):
            n.append(1)
            return {"id": f"r{len(n)}", "label": "x", "places": ["kitchen"], "props": [], "poses": ["standing"],
                    "owner": "none", "target": "self", "after_holding": "none_required"}
        self.assertEqual(len(wm.ensure_routines(table, kpath, ask)), wm.MAX_NEW_CARDS)

    def test_a_rewrite_rereads_only_the_changed_scenes(self):
        seen = []

        def ask(prompt, schema):
            ids = [int(x) for x in __import__("re").findall(r'"scene_id":(\d+)', prompt)]
            seen.append(ids)
            s = st("bedroom", ch("Viv"))
            return {"scenes": [scene(i, s, s) for i in ids]}
        script = {"scenes": [{"id": i, "action": f"a{i}", "end_state": "e"} for i in (1, 2, 3, 4)]}
        cache = {}
        wm.extract(script, K, ask, cache)
        script["scenes"][2]["action"] = "changed"
        wm.extract(script, K, ask, cache)
        self.assertEqual(seen, [[1, 2, 3, 4], [3]])


class TestGateCaching(unittest.TestCase):
    def test_same_script_and_knowledge_do_not_call_the_model_again(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "ep971").mkdir()
        (tmp / "ep971" / "master_script.json").write_text(json.dumps({"scenes": [{"id": 1}]}))
        old = wm.EPISODES
        wm.EPISODES = tmp
        self.addCleanup(setattr, wm, "EPISODES", old)
        n = []

        def ask(prompt, schema):
            n.append(1)
            s = st("bathroom", ch("Viv"))
            return {"scenes": [scene(1, s, s)]}
        self.assertEqual(wm.errors_for("ep971", ask), [])
        self.assertEqual(wm.errors_for("ep971", ask), [])
        self.assertEqual(len(n), 1)


if __name__ == "__main__":
    unittest.main()
