"""
Send finished song files from the laptop to the VM's media library.

The files go to the private GitHub release "media" of this repo (gh CLI, already
signed in on the laptop); the VM deploy workflow copies new ones to the VM.
Nothing is uploaded to YouTube here.

  python pipeline/push_media.py song zoom-around-the-room "output/Episode 3/master.mp4"
  python pipeline/push_media.py song zoom-around-the-room lyrics.srt   (words for the sing-along)
  python pipeline/push_media.py short 1 2 "output/Episode 8/short_2.mp4"   (week 1, Short 2)
  python pipeline/push_media.py list

Song slugs are the keys of "songs" in pipeline/weekly_plan.json.
"""

from __future__ import annotations  # the VM may run Python 3.9

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).parent
PLAN = json.loads((BASE / "weekly_plan.json").read_text(encoding="utf-8"))
TAG = "media"
MAX_BYTES = 2_000_000_000  # GitHub's limit per release file


def asset_name(kind: str, args: list[str], src: Path) -> str:
    ext = src.suffix.lower()
    if kind == "song":
        slug = args[0]
        if slug not in PLAN["songs"]:
            raise SystemExit(f"unknown song slug {slug!r}; use one of: {', '.join(PLAN['songs'])}")
        if ext not in (".mp4", ".srt"):
            raise SystemExit("a song is an .mp4 (the finished song) or an .srt (its words)")
        return f"song--{slug}{ext}"
    week, k = int(args[0]), int(args[1])
    if ext != ".mp4" or k not in (1, 2, 3):
        raise SystemExit("a Short is an .mp4, numbered 1 to 3")
    return f"week{week}--short_{k}.mp4"


def gh(*args, check=True):
    exe = shutil.which("gh")
    if not exe:
        raise SystemExit("the GitHub CLI (gh) is not installed or not on PATH")
    return subprocess.run([exe, *args], capture_output=True, text=True, check=check)


def ensure_release():
    if gh("release", "view", TAG, check=False).returncode != 0:
        gh("release", "create", TAG, "--title", "Media library (VM weekly run)",
           "--notes", "Finished songs and Shorts for pipeline/weekly_run.py. Not public: private repo.")


def push(kind: str, args: list[str], src: Path) -> str:
    if not src.is_file():
        raise SystemExit(f"file not found: {src}")
    if src.stat().st_size >= MAX_BYTES:
        raise SystemExit(f"{src.name} is 2 GB or more; GitHub release files must be smaller")
    name = asset_name(kind, args, src)
    ensure_release()
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / name
        shutil.copy2(src, dst)
        gh("release", "upload", TAG, str(dst), "--clobber")
    return name


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="kind", required=True)
    s = sub.add_parser("song")
    s.add_argument("slug")
    s.add_argument("file")
    sh = sub.add_parser("short")
    sh.add_argument("week")
    sh.add_argument("number")
    sh.add_argument("file")
    sub.add_parser("list")
    a = ap.parse_args()
    if a.kind == "list":
        print(gh("release", "view", TAG, "--json", "assets", "--jq", ".assets[].name", check=False).stdout
              or "no media release yet")
        return
    args = [a.slug] if a.kind == "song" else [a.week, a.number]
    print(f"pushed {push(a.kind, args, Path(a.file))}; the VM picks it up on its next deploy (Saturday or any push)")


if __name__ == "__main__":
    sys.exit(main())
