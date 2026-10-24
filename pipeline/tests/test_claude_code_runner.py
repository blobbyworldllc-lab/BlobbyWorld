"""
Test Suite for Claude Code Runner, QA Integration & Bridge Re-check Behavior
(pipeline/tests/test_claude_code_runner.py)

Covers:
- Zero-charge protection (stripping ANTHROPIC_API_KEY from environment)
- Claude Code CLI argument construction (--tools "", --json-schema)
- Output parsing and error classification (LLMUsageLimitError, LLMUnavailableError)
- Dispatching in call_llm (claude_code vs api)
- Vision QA and Continuity QA routing through llm runner
- Fail-closed deferred recording in qa_vision.process
- Creative Director master script generation through Claude Code
- Bridge re-check of already downloaded takes when resuming after Pro usage limit
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import creative_director
import llm
import muse_bridge
import qa_vision


class ClaudeCodeRunnerTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="claude_code_test_"))
        self.downloads_dir = self.tmp / "downloads"
        self.approved_dir = self.tmp / "queue" / "approved"
        self.episodes_dir = self.tmp / "episodes"
        self.bridge_dir = self.tmp / "muse_bridge"
        self.inbox_dir = self.bridge_dir / "inbox"
        self.outbox_dir = self.bridge_dir / "outbox"
        self.branding_dir = self.tmp / "branding"

        for d in [
            self.downloads_dir,
            self.approved_dir,
            self.episodes_dir,
            self.inbox_dir,
            self.outbox_dir,
            self.branding_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)

        (self.branding_dir / "character_sheet.png").write_bytes(b"sheet")
        (self.branding_dir / "title_characters.png").write_bytes(b"title")

        # Patch paths
        self.orig_PROJECT_ROOT = muse_bridge.PROJECT_ROOT
        self.orig_APPROVED = muse_bridge.APPROVED
        self.orig_DOWNLOADS = muse_bridge.DOWNLOADS
        self.orig_EPISODES = muse_bridge.EPISODES
        self.orig_QA_APPROVED = qa_vision.APPROVED

        muse_bridge.PROJECT_ROOT = self.tmp
        muse_bridge.APPROVED = self.approved_dir
        muse_bridge.DOWNLOADS = self.downloads_dir
        muse_bridge.EPISODES = self.episodes_dir
        qa_vision.APPROVED = self.approved_dir

    def tearDown(self):
        muse_bridge.PROJECT_ROOT = self.orig_PROJECT_ROOT
        muse_bridge.APPROVED = self.orig_APPROVED
        muse_bridge.DOWNLOADS = self.orig_DOWNLOADS
        muse_bridge.EPISODES = self.orig_EPISODES
        qa_vision.APPROVED = self.orig_QA_APPROVED
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestClaudeCodeRunnerAndQA(ClaudeCodeRunnerTestBase):
    def test_01_get_clean_env_strips_anthropic_api_key(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test12345", "OTHER_VAR": "keep"}):
            clean = llm.get_clean_env()
            self.assertNotIn("ANTHROPIC_API_KEY", clean)
            self.assertIn("OTHER_VAR", clean)

    @mock.patch("subprocess.run")
    def test_02_call_claude_code_builds_correct_args_no_tools(self, mock_run):
        mock_proc = mock.MagicMock(returncode=0, stdout="hello from claude", stderr="")
        mock_run.return_value = mock_proc

        res = llm.call_claude_code("test prompt", claude_cmd="claude")
        mock_run.assert_called_once()
        cmd_args = mock_run.call_args[0][0]

        self.assertEqual(cmd_args[0], "claude")
        self.assertIn("-p", cmd_args)
        self.assertIn("test prompt", cmd_args)
        self.assertIn("--tools", cmd_args)
        self.assertIn("", cmd_args)
        self.assertEqual(res, "hello from claude")

    @mock.patch("subprocess.run")
    def test_03_call_claude_code_passes_json_schema(self, mock_run):
        mock_proc = mock.MagicMock(returncode=0, stdout='{"key": "value"}', stderr="")
        mock_run.return_value = mock_proc

        schema = {"type": "object", "properties": {"key": {"type": "string"}}}
        res = llm.call_claude_code("give json", schema=schema)
        cmd_args = mock_run.call_args[0][0]

        self.assertIn("--json-schema", cmd_args)
        self.assertEqual(res, {"key": "value"})

    def test_04_call_claude_code_parses_json_output(self):
        fenced_output = "Here is your JSON:\n```json\n{\"dream_world_ok\": true}\n```"
        parsed = llm._extract_json_from_text(fenced_output)
        self.assertEqual(parsed, {"dream_world_ok": True})

    @mock.patch("subprocess.run")
    def test_05_call_claude_code_detects_usage_limit_error(self, mock_run):
        mock_proc = mock.MagicMock(returncode=1, stdout="", stderr="Usage limit reached for Claude Pro. Try again later.")
        mock_run.return_value = mock_proc

        with self.assertRaises(llm.LLMUsageLimitError) as ctx:
            llm.call_claude_code("prompt")
        self.assertIn("Claude Pro usage limit reached", str(ctx.exception))

    @mock.patch("subprocess.run")
    def test_06_call_claude_code_detects_auth_or_missing_cli(self, mock_run):
        mock_proc = mock.MagicMock(returncode=1, stdout="", stderr="Failed to authenticate: OAuth session expired")
        mock_run.return_value = mock_proc

        with self.assertRaises(llm.LLMUnavailableError) as ctx:
            llm.call_claude_code("prompt")
        self.assertIn("authentication required", str(ctx.exception))

    @mock.patch("llm.call_claude_code")
    def test_07_call_llm_dispatches_to_claude_code_by_default(self, mock_claude):
        mock_claude.return_value = {"status": "ok"}
        with mock.patch("llm.get_configured_backend", return_value="claude_code"):
            res = llm.call_llm("test")
            mock_claude.assert_called_once()
            self.assertEqual(res, {"status": "ok"})

    @mock.patch("llm.call_anthropic_api")
    def test_08_call_llm_dispatches_to_api_when_configured(self, mock_api):
        mock_api.return_value = {"status": "api_ok"}
        res = llm.call_llm("test", backend="api")
        mock_api.assert_called_once()
        self.assertEqual(res, {"status": "api_ok"})

    @mock.patch("llm.call_llm")
    def test_09_vision_qa_uses_claude_code_runner(self, mock_llm):
        mock_llm.return_value = {
            "dream_world_ok": True,
            "frame_verdicts": [
                {
                    "frame_index": 0, "character_present": True, "identity_correct": True,
                    "confidence": "high", "traits": {t: "match" for t in qa_vision.TRAIT_NAMES},
                    "issues": [],
                }
            ],
            "prompt_rewrite": None,
        }
        beat = {"beat_id": "b1", "characters": ["Mom"], "kling_prompt": "Mom waves"}
        dummy_frame = self.tmp / "f1.jpg"
        dummy_frame.write_bytes(b"frame")

        with mock.patch.dict(qa_vision.CONFIG, {"llm": {"backend": "claude_code"}}):
            verdict = qa_vision.vision_qa(beat, [dummy_frame])
            self.assertTrue(verdict["dream_world_ok"])
            mock_llm.assert_called_once()

    @mock.patch("llm.call_llm")
    def test_10_continuity_qa_uses_claude_code_runner(self, mock_llm):
        mock_llm.return_value = {"consistent": True, "confidence": "high", "issues": []}
        f1 = self.tmp / "prev.jpg"
        f1.write_bytes(b"1")
        f2 = self.tmp / "curr.jpg"
        f2.write_bytes(b"2")

        with mock.patch.dict(qa_vision.CONFIG, {"llm": {"backend": "claude_code"}}):
            verdict = qa_vision.continuity_qa(f1, f2)
            self.assertTrue(verdict["consistent"])
            mock_llm.assert_called_once()

    @mock.patch("qa_vision.vision_qa")
    def test_11_qa_vision_process_marks_check_deferred_on_usage_limit(self, mock_vqa):
        mock_vqa.side_effect = qa_vision.QACheckDeferred("Pro limit reached")
        vid = self.tmp / "v.mp4"
        vid.write_bytes(b"video")

        beat_file = self.approved_dir / "test_b1.json"
        beat_file.write_text(json.dumps({"beat_id": "test_b1", "status": "approved"}))

        with mock.patch.object(qa_vision, "extract_keyframes", return_value=[self.tmp / "f1.jpg"]):
            res = qa_vision.process("test_b1", vid)
            self.assertEqual(res, "needs_manual_review")
            saved = json.loads(beat_file.read_text())
            self.assertTrue(saved.get("unjudged"))
            self.assertFalse(saved.get("checker_ran"))
            self.assertIn("the quality check could not run", saved.get("qa_error"))

    @mock.patch("llm.call_llm")
    def test_12_creative_director_uses_claude_code_runner(self, mock_llm):
        mock_script = {
            "episode_id": "ep_test",
            "title": "Test Title",
            "logline": "Test logline",
            "educational_hooks": {"spelling_words": ["cat"], "math_concept": "counting"},
            "song": {"title": "Song", "lyrics": ["sing"]},
            "scenes": [],
        }
        mock_llm.return_value = mock_script
        res = creative_director.generate_master_script("ep_test", "An idea")
        self.assertEqual(res["title"], "Test Title")
        mock_llm.assert_called_once()

    def test_13_bridge_rechecks_existing_downloaded_takes_when_deferred(self):
        """When an earlier run halted because quality check could not run, resume re-checks downloaded takes directly."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beat = {"episode_id": "ep001", "beat_id": "b1", "characters": ["Mom"], "status": "approved"}
        (ep_dir / "beats.json").write_text(json.dumps([beat]))

        # State previously recorded as deferred check
        (self.approved_dir / "b1.json").write_text(json.dumps({
            "beat_id": "b1",
            "status": "needs_manual_review",
            "unjudged": True,
            "checker_ran": False,
            "qa_error": "the quality check could not run: usage limit",
        }))

        # Existing downloaded take in downloads
        take_file = self.downloads_dir / "b1_take_1.mp4"
        take_file.write_bytes(b"already_downloaded_video")

        # On re-run, evaluate_downloaded_takes is called on the existing file without touching inbox
        with mock.patch("muse_bridge.evaluate_downloaded_takes") as mock_eval:
            mock_eval.return_value = (
                "qa_passed",
                {"take_index": 1, "name": "take_1", "file_path": take_file, "snapshot_id": "snap_rechecked"},
                [],
            )
            summary = muse_bridge.run_bridge_for_episode("ep001", bridge_dir=self.bridge_dir)
            self.assertEqual(summary.get("b1"), "qa_passed")
            mock_eval.assert_called_once()
            # Verified: No inbox job was generated
            self.assertFalse((self.inbox_dir / "b1.json").exists())
            # Beat is now approved with snapshot
            saved = json.loads((self.approved_dir / "b1.json").read_text())
            self.assertEqual(saved["status"], "qa_passed")
            self.assertEqual(saved["snapshot_id"], "snap_rechecked")
