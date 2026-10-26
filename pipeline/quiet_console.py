"""
No console windows from pipeline subprocesses.

On Windows, a process that has no console of its own (started by an agent
app, a scheduled task or pythonw) opens a NEW visible console window for every
console program it launches: each ffmpeg/ffprobe/git/claude call. A render or
a test run launches hundreds. Only upscale.py hid its windows.

install() makes every subprocess started by this process hidden by default
(CREATE_NO_WINDOW), but only when this process has no console. Run from a real
PowerShell window, nothing changes: children share that window and interactive
steps (sign-in prompts) keep working. A call that passes its own creationflags
is left alone.
"""

import subprocess

CREATE_NO_WINDOW = 0x08000000
_installed = False


def has_console() -> bool:
    import ctypes
    return bool(ctypes.windll.kernel32.GetConsoleWindow())


def install(os_name: str | None = None, console=has_console) -> bool:
    """True if the patch was applied."""
    import os
    global _installed
    if _installed or (os_name or os.name) != "nt":
        return False
    try:
        if console():
            return False
    except Exception:  # no ctypes.windll: not a normal Windows Python; leave it alone
        return False
    original = subprocess.Popen.__init__

    def init(self, *args, **kwargs):
        kwargs.setdefault("creationflags", CREATE_NO_WINDOW)
        original(self, *args, **kwargs)
    subprocess.Popen.__init__ = init
    subprocess.Popen._quiet_original_init = original
    _installed = True
    return True


def uninstall() -> None:
    global _installed
    original = getattr(subprocess.Popen, "_quiet_original_init", None)
    if original:
        subprocess.Popen.__init__ = original
        del subprocess.Popen._quiet_original_init
    _installed = False
