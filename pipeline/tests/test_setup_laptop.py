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
            with mock.patch("dotenv.dotenv_values", return_value={"TELEGRAM_BOT_TOKEN": "blobby_token", "TELEGRAM_CHAT_ID": "blobby_chat"}):
                env = setup_laptop._env()
                self.assertEqual(env["TELEGRAM_BOT_TOKEN"], "blobby_token")
                self.assertEqual(env["TELEGRAM_CHAT_ID"], "blobby_chat")


if __name__ == "__main__":
    unittest.main()
