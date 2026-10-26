"""Kept so `import headless_env` still works: the console-hiding patch now lives in quiet_console.py.

quiet_console hides child windows only when this process has no console (the case that opened hundreds of
terminal windows), leaves a call alone when it passes its own creationflags, and does nothing from a real
PowerShell window, so interactive sign-in prompts stay visible.
"""

import quiet_console


def patch_headless_subprocess() -> bool:
    return quiet_console.install()


patch_headless_subprocess()
