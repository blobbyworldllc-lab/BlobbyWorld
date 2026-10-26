"""setup_laptop.py --check runs end to end and changes nothing."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


class TestSetupCheck(unittest.TestCase):
    def test_check_mode_reports_without_changing_anything(self):
        bridge = Path(tempfile.mkdtemp(prefix="bridge_")) / "video-bridge"
        status = ROOT / "setup_status.json"
        existed = status.exists()
        env = {**os.environ, "VIDEO_BRIDGE_DIR": str(bridge)}
        env.pop("TELEGRAM_BOT_TOKEN", None)
        out = subprocess.run([sys.executable, str(ROOT / "pipeline" / "setup_laptop.py"), "--check"],
                             capture_output=True, text=True, env=env, timeout=120)
        self.assertIn(out.returncode, (0, 1), out.stderr)
        self.assertIn("Blobby World setup:", out.stdout)
        self.assertFalse(bridge.exists(), "--check must not create folders")
        rows = json.loads(status.read_text())["rows"]
        self.assertTrue({"Latest code", "Claude Code (AI on your Pro plan)",
                         "Muse bridge folder"} <= {r["check"] for r in rows})
        if not existed:
            status.unlink()

    def test_blobby_env_overrides_system_env(self):
        sys.path.insert(0, str(ROOT / "pipeline"))
        import setup_laptop
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "rogue_token", "TELEGRAM_CHAT_ID": "rogue_chat"}):
            env_file = Path(tempfile.mkdtemp()) / ".env"
            env_file.write_text('# Blobby World bot\nTELEGRAM_BOT_TOKEN="blobby_token"\n'
                                "export TELEGRAM_CHAT_ID=blobby_chat  # the channel\nEMPTY=\n")
            # works with or without python-dotenv installed (CI has none)
            with mock.patch.object(setup_laptop, "ENV_FILE", env_file):
                env = setup_laptop._env()
                self.assertEqual(env["TELEGRAM_BOT_TOKEN"], "blobby_token")
                self.assertEqual(env["TELEGRAM_CHAT_ID"], "blobby_chat")
                self.assertEqual(setup_laptop._read_env_file(env_file)["EMPTY"], "")
                self.assertIsNone(env.get("EMPTY"), "empty values never override")


if __name__ == "__main__":
    unittest.main()

class TestAnalyticsTask(unittest.TestCase):
    """The daily analytics task pointed at '\\C:\\...\\python.exe\\\\' (quotes mangled by schtasks) and
    setup called that task 'scheduled' because it merely existed."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "pipeline"))
        import setup_laptop
        self.sl = setup_laptop
        self.tmp = Path(tempfile.mkdtemp())
        self.exe = self.tmp / "python.exe"
        self.exe.write_text("x")

    def test_a_mangled_or_missing_program_is_broken_a_real_one_is_not(self):
        self.assertTrue(self.sl.target_is_broken("\\" + str(self.exe) + "\\\\"))
        self.assertTrue(self.sl.target_is_broken(str(self.tmp / "missing.exe")))
        self.assertTrue(self.sl.target_is_broken(""))
        self.assertFalse(self.sl.target_is_broken(str(self.exe)))
        self.assertFalse(self.sl.target_is_broken(f'"{self.exe}" "{self.tmp / "a.py"}"'))

    def test_task_target_is_read_from_the_verbose_listing(self):
        out = "TaskName: \\BlobbyWorldAnalytics\nTask To Run:   C:\\x\\run.cmd\nStatus: Ready\n"
        self.assertEqual(self.sl.task_target(out), "C:\\x\\run.cmd")

    def test_launcher_holds_the_quotes_so_schtasks_gets_a_plain_path(self):
        with mock.patch.object(self.sl, "ROOT", self.tmp):
            cmd = self.sl.analytics_launcher()
        text = cmd.read_text()
        self.assertIn(f'"{sys.executable}"', text)
        self.assertIn("analytics.py", text)
        self.assertEqual(cmd.parent, self.tmp)

    def test_a_broken_existing_task_is_repaired_with_a_quote_free_target(self):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if "/Query" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "Task To Run: \\" + str(self.exe) + "\\\\\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        report = self.sl.Report()
        with mock.patch.object(self.sl, "WINDOWS", True), mock.patch.object(self.sl, "run", fake_run), \
                mock.patch.object(self.sl, "ROOT", self.tmp):
            self.sl.schedule_analytics(report, fix=True)
        create = next(c for c in calls if "/Create" in c)
        target = create[create.index("/TR") + 1]
        self.assertNotIn('"', target)
        self.assertTrue(target.endswith("run_analytics.cmd"))
        self.assertEqual(report.rows[-1]["state"], "fixed")
        self.assertIn("repaired", report.rows[-1]["detail"])

    def test_a_healthy_task_is_left_alone(self):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, f"Task To Run: {self.exe}\n", "")
        report = self.sl.Report()
        with mock.patch.object(self.sl, "WINDOWS", True), mock.patch.object(self.sl, "run", fake_run):
            self.sl.schedule_analytics(report, fix=True)
        self.assertFalse(any("/Create" in c for c in calls))
        self.assertEqual(report.rows[-1]["state"], "ok")


class TestSignInCooldown(unittest.TestCase):
    """A loop re-running setup opened a new Claude sign-in tab every few seconds."""

    def test_a_second_sign_in_within_the_hour_is_refused_and_after_it_is_allowed(self):
        sys.path.insert(0, str(ROOT / "pipeline"))
        import setup_laptop
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(setup_laptop, "ROOT", tmp):
            self.assertTrue(setup_laptop.sign_in_allowed("claude", now=1000.0))
            self.assertFalse(setup_laptop.sign_in_allowed("claude", now=1010.0))
            self.assertFalse(setup_laptop.sign_in_allowed("claude", now=1000.0 + 3599))
            self.assertTrue(setup_laptop.sign_in_allowed("claude", now=1000.0 + 3601))
            self.assertTrue(setup_laptop.sign_in_allowed("youtube", now=1010.0), "each service has its own clock")

    def test_check_claude_opens_the_browser_once_however_often_it_runs(self):
        sys.path.insert(0, str(ROOT / "pipeline"))
        import setup_laptop
        tmp = Path(tempfile.mkdtemp())
        opened = []
        fake_status = subprocess.CompletedProcess([], 0, '{"loggedIn": false}', "")
        with mock.patch.object(setup_laptop, "ROOT", tmp), mock.patch.object(setup_laptop.shutil, "which", return_value="claude"), \
                mock.patch.object(setup_laptop, "run", return_value=fake_status), \
                mock.patch.object(setup_laptop.subprocess, "run", side_effect=lambda *a, **k: opened.append(a)):
            for _ in range(20):
                setup_laptop.check_claude(setup_laptop.Report(), fix=True, interactive=True)
        self.assertEqual(len(opened), 1)
