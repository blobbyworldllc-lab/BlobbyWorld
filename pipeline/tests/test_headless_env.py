"""headless_env is a thin entry point to quiet_console (tested in test_quiet_console.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import headless_env  # noqa: E402
import quiet_console  # noqa: E402


class TestHeadlessEnv(unittest.TestCase):
    def test_it_delegates_to_quiet_console(self):
        self.assertIs(headless_env.quiet_console, quiet_console)

    def test_off_windows_nothing_is_patched(self):
        import subprocess
        before = subprocess.Popen
        self.assertFalse(headless_env.patch_headless_subprocess() and sys.platform != "win32")
        self.assertIs(subprocess.Popen, before)


if __name__ == "__main__":
    unittest.main()
