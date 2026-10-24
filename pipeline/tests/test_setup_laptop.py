"""setup_laptop.py --check runs end to end and changes nothing."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
