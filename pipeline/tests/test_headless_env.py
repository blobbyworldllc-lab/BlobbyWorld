"""Tests for headless execution environment on Windows."""

import subprocess
import sys
import headless_env


def test_headless_popen_patch():
    assert getattr(subprocess.Popen, "_is_headless_patched", False) is True
    
    if sys.platform == "win32":
        # Launch a python subprocess and verify it runs headlessly
        p = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(0)"])
        p.wait()
        assert p.returncode == 0
