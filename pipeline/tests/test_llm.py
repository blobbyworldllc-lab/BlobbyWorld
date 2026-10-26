"""llm.py: the Claude Code CLI backend that runs AI steps on the Claude
subscription instead of a pay-per-token API key."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import llm  # noqa: E402

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}},
          "required": ["ok"], "additionalProperties": False}


class FakeRun:
    def __init__(self, stdout=None, returncode=0, raise_exc=None):
        self.stdout = stdout if stdout is not None else json.dumps(
            {"type": "result", "subtype": "success", "is_error": False,
             "result": '{"ok": true}', "structured_output": {"ok": True}})
        self.returncode, self.raise_exc = returncode, raise_exc
        self.cmd = self.env = None

    def __call__(self, cmd, **kw):
        self.cmd, self.env = cmd, kw.get("env")
        self.stdin_prompt = kw.get("input")
        if self.raise_exc:
            raise self.raise_exc
        return subprocess.CompletedProcess(cmd, self.returncode, self.stdout, "")


class TestClaudeCodeBackend(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(llm.shutil, "which", return_value="/usr/bin/claude")
        p.start()
        self.addCleanup(p.stop)
        self.tmp = Path(tempfile.mkdtemp(prefix="llm_"))

    def test_returns_structured_output(self):
        run = FakeRun()
        self.assertEqual(llm.claude_code_json("hi", SCHEMA, runner=run), {"ok": True})
        self.assertIn("--json-schema", run.cmd)
        self.assertEqual(json.loads(run.cmd[run.cmd.index("--json-schema") + 1]), SCHEMA)

    def test_never_bills_an_api_key(self):
        run = FakeRun()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-x", "ANTHROPIC_AUTH_TOKEN": "t"}):
            llm.claude_code_json("hi", SCHEMA, runner=run)
        self.assertNotIn("ANTHROPIC_API_KEY", run.env)
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", run.env)

    def test_images_get_read_tool_and_their_folders(self):
        img = self.tmp / "frame.jpg"
        img.write_bytes(b"x")
        run = FakeRun()
        llm.claude_code_json("look", SCHEMA, [img], runner=run)
        self.assertEqual(run.cmd[run.cmd.index("--tools") + 1], "Read")
        self.assertEqual(run.cmd[run.cmd.index("--add-dir") + 1], str(self.tmp.resolve()))

    def test_prompt_names_every_image_file(self):
        img = self.tmp / "frame.jpg"
        img.write_bytes(b"x")
        run = FakeRun()
        llm.claude_code_json("pick the best", SCHEMA, [img], runner=run)
        prompt = run.stdin_prompt
        self.assertIn(str(img.resolve()), prompt)
        self.assertTrue(prompt.endswith("pick the best"))

    def test_prompt_already_naming_images_is_unchanged(self):
        img = self.tmp / "frame.jpg"
        img.write_bytes(b"x")
        run = FakeRun()
        text = llm.image_list_text([("REF", img)]) + "\nlook"
        llm.claude_code_json(text, SCHEMA, [img], runner=run)
        self.assertEqual(run.stdin_prompt, text)

    def test_prompt_rides_stdin_never_argv(self):
        # Windows caps a command line at ~32K characters; the vision-QA prompt
        # broke it (ep007, 2026-10-26), so the prompt may never be an argument.
        run = FakeRun()
        long_prompt = "x" * 100_000
        llm.claude_code_json(long_prompt, SCHEMA, runner=run)
        self.assertEqual(run.stdin_prompt, long_prompt)
        self.assertTrue(all(len(str(c)) < 5_000 for c in run.cmd),
                        "no oversized command-line argument")

    def test_no_images_means_no_tools(self):
        run = FakeRun()
        llm.claude_code_json("hi", SCHEMA, runner=run)
        self.assertEqual(run.cmd[run.cmd.index("--tools") + 1], "")

    def test_system_prompt_and_model_passed(self):
        run = FakeRun()
        llm.claude_code_json("hi", SCHEMA, system="be brief", model="opus", runner=run)
        self.assertEqual(run.cmd[run.cmd.index("--system-prompt") + 1], "be brief")
        self.assertEqual(run.cmd[run.cmd.index("--model") + 1], "opus")

    def test_failures_are_unavailable_never_a_pass(self):
        cases = [
            FakeRun(stdout=json.dumps({"subtype": "success", "is_error": True,
                                       "result": "Claude usage limit reached"})),
            FakeRun(stdout=json.dumps({"subtype": "error_max_turns", "is_error": False})),
            FakeRun(stdout=json.dumps({"subtype": "success", "is_error": False, "result": "hi"})),
            FakeRun(stdout="not json", returncode=1),
            FakeRun(raise_exc=subprocess.TimeoutExpired("claude", 5)),
        ]
        for run in cases:
            with self.assertRaises(llm.LLMUnavailable):
                llm.claude_code_json("hi", SCHEMA, runner=run)

    def test_missing_cli_is_unavailable(self):
        with mock.patch.object(llm.shutil, "which", return_value=None):
            with self.assertRaises(llm.LLMUnavailable) as cm:
                llm.claude_code_json("hi", SCHEMA, runner=FakeRun())
        self.assertIn("not installed", str(cm.exception))

    def test_missing_image_is_unavailable(self):
        with self.assertRaises(llm.LLMUnavailable):
            llm.claude_code_json("hi", SCHEMA, [self.tmp / "nope.jpg"], runner=FakeRun())

    def test_backend_default_and_setting(self):
        self.assertEqual(llm.backend({}), "api")
        self.assertEqual(llm.backend({"llm": {"backend": "claude_code"}}), "claude_code")
        live = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(llm.backend(live), "claude_code", "pipeline must default to the subscription")


class TestFallbackChain(unittest.TestCase):
    """A question that carries images may only be answered by a model that can
    see them: the text-only ChatGPT bridge once judged ep007 vision-QA frames
    it could not see (2026-10-26)."""

    def setUp(self):
        # Keep test runs out of the real fallback ledger.
        p = mock.patch.object(llm, "FALLBACK_LOG", Path(tempfile.mkdtemp()) / "fb.jsonl")
        p.start()
        self.addCleanup(p.stop)

    def test_text_only_fallback_never_answers_an_image_question(self):
        with mock.patch.object(llm, "_gemini_fallback", return_value=None) as gem, \
                mock.patch.object(llm, "_chatgpt_fallback") as chat:
            out = llm._try_fallback("p", SCHEMA, images=[Path("f.jpg")], reason="x")
        self.assertIsNone(out, "no vision model answered, so there is no answer")
        chat.assert_not_called()
        gem.assert_called_once()

    def test_text_question_still_reaches_chatgpt(self):
        with mock.patch.object(llm, "_gemini_fallback", return_value=None), \
                mock.patch.object(llm, "_chatgpt_fallback", return_value={"ok": True}):
            self.assertEqual(llm._try_fallback("p", SCHEMA), {"ok": True})

    def test_every_answer_names_its_engine(self):
        run = FakeRun()
        llm.claude_code_json("hi", SCHEMA, runner=run)
        # A fake runner skips the real-call bookkeeping, so set it directly:
        with mock.patch.object(llm, "_gemini_fallback", return_value=None), \
                mock.patch.object(llm, "_chatgpt_fallback", return_value={"ok": True}):
            llm._try_fallback("p", SCHEMA)
        self.assertEqual(llm.last_answer_via(), "chatgpt")


if __name__ == "__main__":
    unittest.main()
