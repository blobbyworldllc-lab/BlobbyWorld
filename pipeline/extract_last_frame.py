"""
Frame-chaining helper.

Extracts the LAST frame of a generated clip as a JPG. That frame is uploaded
to Kling's "Add start and end frames" panel as the START frame of the next
beat's generation, so Mom, Vroom, and Zoom-Bot carry over identically
between clips (Kling loses character context across independent generations).

Usage:
  python pipeline/extract_last_frame.py --beat ep003_beat_02
  python pipeline/extract_last_frame.py --video path\to\clip.mp4 --out frame.jpg
"""

import argparse
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
DOWNLOADS = BASE / "downloads"
FRAMES = BASE / "chain_frames"


def extract_last_frame(video: Path, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    # -sseof -0.5: seek to half a second before the end, take the last frame
    subprocess.run(
        ["ffmpeg", "-v", "error", "-sseof", "-0.5", "-i", str(video),
         "-update", "1", "-frames:v", "1", "-q:v", "2", str(out), "-y"],
        check=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat", help="beat id; reads downloads/<beat>.mp4")
    ap.add_argument("--video", help="explicit video path")
    ap.add_argument("--out", help="explicit output path")
    args = ap.parse_args()

    if args.beat:
        video = DOWNLOADS / f"{args.beat}.mp4"
        out = FRAMES / f"{args.beat}_lastframe.jpg"
    else:
        video = Path(args.video)
        out = Path(args.out) if args.out else video.with_suffix(".lastframe.jpg")

    print(extract_last_frame(video, out))


if __name__ == "__main__":
    main()
