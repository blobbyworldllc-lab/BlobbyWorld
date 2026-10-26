"""Faster scripting: code auto-fix, scene-patch rewrites, fast model for
mechanical passes, per-call timing log."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import creative_director as cd  # noqa: E402
import llm  # noqa: E402
import story_lint  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"
MUSE = {"clip_seconds_min": 8, "clip_seconds_max": 12}


def script():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class TestAutofix(unittest.TestCase):
    def test_missing_enter_and_exit_fixed_in_code(self):
        s = script()
        s["scenes"][3]["characters"].append("Mom")  # pops in, then vanishes
        self.assertTrue(story_lint.lint(s, MUSE)["errors"])
        fixed, changes = story_lint.autofix(s)
        self.assertEqual(story_lint.lint(fixed, MUSE)["errors"], [])
        self.assertIn("scene 4: Mom now enters", changes)
        self.assertNotIn("Mom", s["scenes"][3].get("enters", []), "the input is not modified")

    def test_clean_script_unchanged(self):
        fixed, changes = story_lint.autofix(script())
        self.assertEqual(changes, [])
        self.assertEqual(fixed, script())


class TestPatchRevision(unittest.TestCase):
    def test_only_changed_scenes_come_back_and_merge_in_place(self):
        s = script()
        new4 = copy.deepcopy(s["scenes"][3])
        new4["action"] = "Zoom-Bot slurps bubbles in a big circle."
        merged = cd.apply_patch(s, {"changed_scenes": [new4], "title": "Bubble Trouble!!"})
        self.assertEqual([sc["id"] for sc in merged["scenes"]], [sc["id"] for sc in s["scenes"]])
        self.assertEqual(merged["scenes"][3]["action"], new4["action"])
        self.assertEqual(merged["scenes"][2], s["scenes"][2])
        self.assertEqual(merged["title"], "Bubble Trouble!!")

    def test_every_episode_field_a_note_can_name_is_patchable(self):
        # Ep007: the editor asked 3 rounds running for story/hooks fixes the
        # patch couldn't carry, so they were never made.
        top = set(cd.MASTER_SCRIPT_SCHEMA["properties"]) - {"episode_id", "scenes"}
        self.assertEqual(top, set(cd.PATCH_SCHEMA["properties"]) - {"changed_scenes"})
        s = script()
        story = {**s["story"], "lesson": "Brush the back teeth too."}
        merged = cd.apply_patch(s, {"changed_scenes": [], "story": story,
                                    "logline": "New logline.", "educational_hooks": {"x": 1}})
        self.assertEqual(merged["story"]["lesson"], "Brush the back teeth too.")
        self.assertEqual(merged["logline"], "New logline.")
        self.assertEqual(merged["educational_hooks"], {"x": 1})
        self.assertEqual(merged["episode_id"], s["episode_id"])

    def _revise(self, notes):
        seen = {}

        def fake(prompt, schema, **kw):
            seen.update(kw, schema=schema)
            return {"changed_scenes": []}
        with mock.patch.object(cd.llm, "claude_code_json", fake), \
                mock.patch.dict(cd.CONFIG, {"llm": {"backend": "claude_code", "model": None,
                                                    "fast_model": "sonnet"}}):
            out = cd.revise_master_script("ep990", script(), notes)
        return out, seen

    def test_editor_notes_use_the_main_model_and_a_patch(self):
        out, seen = self._revise("Scores below 7: hook 5/10\n- start mid-explosion")
        self.assertIsNone(seen["model"])
        self.assertIs(seen["schema"], cd.PATCH_SCHEMA)
        self.assertEqual(out, script())

    def test_fix_only_passes_use_the_fast_model(self):
        _, seen = self._revise("Fix ONLY these flow errors from the story gate; keep every other change:\n- x")
        self.assertEqual(seen["model"], "sonnet")


class TestTimingLog(unittest.TestCase):
    def test_every_call_is_timed(self):
        log = Path(tempfile.mkdtemp()) / "t.jsonl"

        def runner(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 0, json.dumps(
                {"subtype": "success", "structured_output": {"ok": True}}), "")
        def other_fake(cmd, **kw):
            return runner(cmd, **kw)
        with mock.patch.object(llm, "TIMINGS", log), mock.patch.object(llm.shutil, "which", return_value="claude"), \
                mock.patch.object(llm.subprocess, "run", runner):
            llm.claude_code_json("Write the outline", {"type": "object"}, model="sonnet", runner=llm.subprocess.run)
            llm.claude_code_json("x", {"type": "object"}, runner=other_fake)  # test fakes are never logged
        self.assertEqual(len(log.read_text().splitlines()), 1)
        row = json.loads(log.read_text().splitlines()[0])
        self.assertEqual((row["model"], row["ok"]), ("sonnet", True))
        self.assertIn("Write the outline", row["task"])


class TestFastCalls(unittest.TestCase):
    """Measured on ep007: one review went from 35 s to 11 s on the same model
    once its answer was short; the CLI also waited 3 s for stdin per call."""

    def test_cli_never_waits_for_stdin(self):
        seen = {}

        def runner(cmd, **kw):
            seen.update(kw)
            return subprocess.CompletedProcess(cmd, 0, json.dumps(
                {"subtype": "success", "structured_output": {"ok": True}}), "")
        with mock.patch.object(llm.shutil, "which", return_value="claude"):
            llm.claude_code_json("x", {"type": "object"}, runner=runner)
        # The prompt rides stdin and closes it, so the CLI never waits on a terminal.
        self.assertEqual(seen.get("input"), "x")
        self.assertNotIn("stdin", seen)

    def test_editor_and_critic_answers_are_capped(self):
        import prompt_qa
        import story_review as sr
        props = sr.REVIEW_SCHEMA["properties"]
        self.assertEqual(props["scene_notes"]["maxItems"], sr.MAX_SCENE_NOTES)
        self.assertEqual(props["overall_notes"]["maxItems"], 3)
        self.assertIn("Be brief", sr.build_prompt(script()))
        item = prompt_qa.CRITIC_SCHEMA["properties"]["beats"]["items"]["properties"]
        self.assertEqual(item["problems"]["maxItems"], 3)

    def test_scripts_go_to_the_model_as_compact_json(self):
        import story_review as sr
        self.assertNotIn('\n  "scenes"', sr.build_prompt(script()))


class TestFallbackIsVisible(unittest.TestCase):
    """A review or prompt check answered by Gemini/ChatGPT must say so in its result."""

    def test_fallback_answers_are_counted_and_stored(self):
        log = Path(tempfile.mkdtemp()) / "fb.jsonl"
        before = llm.fallback_calls()
        with mock.patch.object(llm, "FALLBACK_LOG", log), \
                mock.patch.object(llm, "_chatgpt_fallback", return_value={"ok": True}):
            self.assertEqual(llm._try_fallback("Score this script", {"type": "object"}), {"ok": True})
        self.assertEqual(llm.fallback_calls(), before + 1)
        self.assertEqual(json.loads(log.read_text().splitlines()[0])["via"], "chatgpt")

    def test_reviews_record_how_many_fallback_answers_exist(self):
        import story_review as sr
        ep = Path(tempfile.mkdtemp())
        sr.save_review(ep, script(), {"verdict": "pass", "scores": {}}, [])
        saved = json.loads((ep / "story_ai_review.json").read_text())
        self.assertEqual(saved["fallback_calls"], llm.fallback_calls())


if __name__ == "__main__":
    unittest.main()
