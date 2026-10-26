"""quiet_console: no stray console windows, and no change when run from a real console."""

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import quiet_console as qc  # noqa: E402


class TestQuietConsole(unittest.TestCase):
    def tearDown(self):
        qc.uninstall()

    def test_without_a_console_children_get_no_window_unless_the_caller_chose_flags(self):
        seen = []
        real = subprocess.Popen.__init__
        subprocess.Popen.__init__ = lambda self, *a, **k: seen.append(k)
        try:
            self.assertTrue(qc.install(os_name="nt", console=lambda: False))
            subprocess.Popen(["ffmpeg"])
            subprocess.Popen(["claude"], creationflags=0)       # an interactive step opts out
            self.assertEqual(seen[0]["creationflags"], qc.CREATE_NO_WINDOW)
            self.assertEqual(seen[1]["creationflags"], 0)
        finally:
            qc.uninstall()
            subprocess.Popen.__init__ = real

    def test_from_a_real_console_or_off_windows_nothing_changes(self):
        before = subprocess.Popen.__init__
        self.assertFalse(qc.install(os_name="nt", console=lambda: True))
        self.assertFalse(qc.install(os_name="posix", console=lambda: False))
        self.assertIs(subprocess.Popen.__init__, before)

    def test_every_pipeline_entry_point_installs_it(self):
        root = Path(__file__).resolve().parent.parent
        self.assertIn("quiet_console.install()", (root / "paths.py").read_text())
        self.assertIn("quiet_console.install()", (root / "llm.py").read_text())


if __name__ == "__main__":
    unittest.main()
