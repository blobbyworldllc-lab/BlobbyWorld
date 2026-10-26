"""Lightweight headless execution setup for Windows.

Prevents subprocess.Popen / subprocess.run from popping up unmanaged, visible
PowerShell or cmd.exe console windows or Windows Terminal tabs by defaulting
creationflags to CREATE_NO_WINDOW (0x08000000) on Windows.
"""

import subprocess
import sys

_NO_WINDOW_FLAG = 0x08000000  # subprocess.CREATE_NO_WINDOW


def patch_headless_subprocess() -> None:
    """Enforce CREATE_NO_WINDOW by default for all subprocess invocations on win32."""
    if sys.platform != "win32":
        return

    orig_popen = subprocess.Popen

    if getattr(orig_popen, "_is_headless_patched", False):
        return

    class SilentPopen(orig_popen):
        def __init__(self, *args, **kwargs):
            if "creationflags" not in kwargs:
                kwargs["creationflags"] = _NO_WINDOW_FLAG
            else:
                kwargs["creationflags"] |= _NO_WINDOW_FLAG
            super().__init__(*args, **kwargs)

    SilentPopen._is_headless_patched = True
    subprocess.Popen = SilentPopen


# Auto-apply on import
patch_headless_subprocess()
