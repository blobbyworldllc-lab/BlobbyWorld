"""
Video encoder choice and laptop-friendly process priority.

Every encode in the pipeline (shots, the episode master, cold open, upscaled
clips, Shorts) asks here for its encoder arguments. With config.json ->
video.encoder = "auto" (default), the laptop's hardware encoder is used when
it works (NVIDIA NVENC, Intel Quick Sync, AMD AMF): typically 5-10x faster
than the CPU and leaves the processor free. Otherwise libx264 on the CPU,
with a fast preset for in-between files (they are re-encoded later) and the
quality preset only for files that are published.

lower_priority() makes the pipeline and every ffmpeg / upscaler it starts
run below normal priority, so the laptop stays responsive while it works.
"""

import functools
import json
import os
import platform
import subprocess
from pathlib import Path

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))

HARDWARE = ("h264_nvenc", "h264_qsv", "h264_amf")


def video_args(quality: int, final: bool = True, encoder: str | None = None) -> list[str]:
    """ffmpeg output args for H.264 at roughly x264-CRF `quality`, pixel
    format included. `final` = a file that is published (slower, better)."""
    enc = encoder or pick()
    q = str(quality)
    if enc == "h264_nvenc":
        return ["-c:v", enc, "-preset", "p5" if final else "p2", "-rc", "vbr", "-cq", q, "-b:v", "0",
                "-pix_fmt", "yuv420p"]
    if enc == "h264_qsv":
        return ["-c:v", enc, "-preset", "medium" if final else "veryfast", "-global_quality", q,
                "-pix_fmt", "nv12"]
    if enc == "h264_amf":
        return ["-c:v", enc, "-quality", "quality" if final else "speed", "-rc", "cqp",
                "-qp_i", q, "-qp_p", q, "-qp_b", q, "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", q, "-preset", "medium" if final else "veryfast",
            "-pix_fmt", "yuv420p"]


def _works(encoder: str, runner=subprocess.run) -> bool:
    """A real 1-second 4K test encode: being listed by ffmpeg doesn't mean the
    hardware and driver are there."""
    try:
        out = runner(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=3840x2160:rate=30:duration=1",
                      *video_args(20, final=True, encoder=encoder), "-f", "null", "-"],
                     capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0


@functools.lru_cache(maxsize=1)
def pick() -> str:
    wanted = (CONFIG.get("video") or {}).get("encoder", "auto")
    if wanted not in ("auto", None, ""):
        return wanted
    return next((e for e in HARDWARE if _works(e)), "libx264")


def lower_priority() -> None:
    """Run this process (and the ffmpeg/upscaler children it starts) below
    normal priority. Safe to call more than once."""
    try:
        if platform.system() == "Windows":
            import ctypes
            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            kernel32 = ctypes.windll.kernel32
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        elif os.nice(0) < 10:
            os.nice(10 - os.nice(0))
    except (OSError, AttributeError):
        pass
