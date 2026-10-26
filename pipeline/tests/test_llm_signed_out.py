"""A signed-out Claude Code must never be started in a loop (each start opened a browser sign-in tab)."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import llm  # noqa: E402


def status(logged_in):
    return lambda *a, **k: subprocess.CompletedProcess(a[0], 0, json.dumps({"loggedIn": logged_in}), "")


class TestSignedOut(unittest.TestCase):
    def setUp(self):
        self.stamp = Path(tempfile.mkdtemp()) / ".claude_signed_out"
        for p in (mock.patch.object(llm, "SIGNED_OUT_FILE", self.stamp),
                  mock.patch.dict(llm._status_seen, {"at": 0.0, "ok": None})):
            p.start()
            self.addCleanup(p.stop)

    def test_signed_out_stops_every_caller_without_starting_the_cli(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return status(False)(cmd)
        with self.assertRaises(llm.LLMUnavailable) as cm:
            llm.require_signed_in("claude", run=run, now=1000.0)
        self.assertIn("claude auth login", str(cm.exception))
        for t in (1001.0, 1100.0, 1599.0):              # a retry loop: no more status calls, no CLI starts
            with self.assertRaises(llm.LLMUnavailable):
                llm.require_signed_in("claude", run=run, now=t)
        self.assertEqual(len(calls), 1)
        self.assertTrue(self.stamp.exists())

    def test_after_the_cooldown_it_checks_again_and_signing_in_clears_the_stamp(self):
        llm._note_signed_out(1000.0)
        llm.require_signed_in("claude", run=status(True), now=1000.0 + llm.SIGNED_OUT_SECONDS + 1)
        self.assertFalse(self.stamp.exists())

    def test_signed_in_status_is_cached_so_each_call_does_not_run_it(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return status(True)(cmd)
        for t in (2000.0, 2010.0, 2020.0):
            llm.require_signed_in("claude", run=run, now=t)
        self.assertEqual(len(calls), 1)

    def test_a_status_check_that_cannot_run_does_not_block(self):
        def run(cmd, **kw):
            raise OSError("no such file")
        llm.require_signed_in("claude", run=run, now=3000.0)
        self.assertFalse(self.stamp.exists())

    def test_a_login_error_from_a_real_call_marks_the_cli_signed_out(self):
        err = {"is_error": True, "subtype": "error", "result": "Not logged in - Please run /login"}
        runs = []

        def fake_run(cmd, **kw):
            runs.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, json.dumps(err), "")
        with mock.patch.object(llm.shutil, "which", return_value="claude"), \
                mock.patch.object(llm, "require_signed_in", lambda exe: None), \
                mock.patch.object(llm.subprocess, "run", fake_run), \
                mock.patch.object(llm, "_try_fallback", return_value=None), \
                mock.patch.object(llm, "_log_timing", lambda *a, **k: None):
            with self.assertRaises(llm.LLMUnavailable):
                llm.claude_code_json("x", {"type": "object"}, runner=llm.subprocess.run)
        self.assertTrue(llm.signed_out_recently())


if __name__ == "__main__":
    unittest.main()
