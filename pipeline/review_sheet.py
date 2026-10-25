"""
Review sheets: small pictures of a finished episode that can be committed.

The finished videos are hundreds of MB and stay on the laptop (git ignores
*.mp4), so nobody else can look at them. This makes, for the master and every
Short in the episode's output folder, one contact sheet (a frame every few
seconds) plus a few measured facts, and writes them into
pipeline/episodes/<ep>/review/ (small, tracked in git) together with the
thumbnail. A cloud session or a reviewer can then look at the real result.

Usage:
  python pipeline/review_sheet.py --episode ep007
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import episode_paths  # noqa: E402
from paths import EPISODES  # noqa: E402

COLUMNS, THUMB_W = 6, 320


def probe(video: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
                          "-show_entries", "format=duration,size", "-of", "json", str(video)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    return {"seconds": round(float(d["format"]["duration"]), 1), "width": v.get("width"),
            "height": v.get("height"), "mb": round(int(d["format"]["size"]) / 1e6, 1),
            "has_audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def loudness(video: Path) -> float | None:
    """Integrated loudness in LUFS (YouTube plays at -14)."""
    err = subprocess.run(["ffmpeg", "-nostats", "-i", str(video), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return float(m[-1]) if m else None


def contact_sheet(video: Path, out: Path, seconds: float, every: float | None = None) -> int:
    every = every or max(2.0, round(seconds / 24, 1))
    frames = max(1, int(seconds // every))
    rows = -(-frames // COLUMNS)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    f"fps=1/{every},scale={THUMB_W}:-1,tile={COLUMNS}x{rows}", "-frames:v", "1",
                    "-q:v", "4", str(out)], check=True)
    return frames


def review(episode: str, root: Path | None = None) -> dict:
    src = episode_paths.output_dir(episode, create=False, root=root)
    dest = (Path(root) / "pipeline" / "episodes" if root else EPISODES) / episode / "review"
    dest.mkdir(parents=True, exist_ok=True)
    report = {"episode": episode, "videos": {}}
    for video in sorted(src.glob("*.mp4")):
        info = probe(video)
        info["loudness_lufs"] = loudness(video) if info["has_audio"] else None
        info["frames_in_sheet"] = contact_sheet(video, dest / f"{video.stem}_sheet.jpg", info["seconds"])
        report["videos"][video.name] = info
    thumb = src / "thumbnail.jpg"
    if thumb.exists():
        shutil.copy2(thumb, dest / "thumbnail.jpg")
    (dest / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    r = review(args.episode)
    if not r["videos"]:
        sys.exit(f"No videos in {episode_paths.output_dir(args.episode, create=False)}")
    for name, v in r["videos"].items():
        print(f"{name}: {v['width']}x{v['height']}, {v['seconds']}s, {v['mb']} MB, loudness {v['loudness_lufs']}")
    print(f"Sheets in pipeline/episodes/{args.episode}/review/ - commit and push them so they can be looked at.")


if __name__ == "__main__":
    main()
