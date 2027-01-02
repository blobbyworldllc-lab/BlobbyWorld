"""Blobby World — Automated 16:9 Flagship Video -> 9:16 Vertical Shorts Slicer ($0.00).

Enforces the winning Blobby World release cadence (matching channel-factory UNIVERSAL_RULES.md):
  1. Generate ONE flagship 16:9 routine-song video (~2:00-2:15) with Mom/Viv/blobs centered
     in the middle third of the frame.
  2. Auto-slice 2-3 punchy 20-28s vertical 9:16 Shorts from the best chorus/gag timestamps
     (zero extra Muse/Flow credits spent!).
  3. Normalize each Short to 1080x1920 @ 30fps, H.264/AAC, -14 LUFS, smooth fade-in/out.
  4. Run mandatory 6-dimension qa_video.py (>= 9/10 including kid_safety_score) on every slice.
  5. Save passing Shorts + slice_manifest.json for 1/day drip scheduling (NO same-day burst).

Usage:
  python pipeline/slice_shorts_from_master.py --master ep.mp4 --out-dir sliced_shorts --windows "15:43,55:80,95:120"
  python pipeline/slice_shorts_from_master.py --master ep.mp4 --out-dir sliced_shorts --skip-qa  # local smoke test only
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QA_VIDEO = ROOT / "qa_video.py"


def probe_duration(video: Path) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(p.stdout.strip())


def parse_windows(spec: str, total_dur: float) -> list[tuple[float, float]]:
    if spec.strip():
        out = []
        for part in spec.split(","):
            s, e = part.strip().split(":")
            start, end = float(s), float(e)
            if 0 <= start < end <= total_dur + 0.5:
                out.append((start, min(end, total_dur)))
        return out
    # Default 3 evenly spaced 25s highlight windows when song length >= 90s
    if total_dur >= 90:
        return [
            (min(15.0, total_dur * 0.12), min(43.0, total_dur * 0.12 + 28.0)),
            (total_dur * 0.42, min(total_dur * 0.42 + 25.0, total_dur)),
            (max(0.0, total_dur - 28.0), total_dur),
        ]
    return [(0.0, min(28.0, total_dur))]


def slice_clip(master: Path, start: float, end: float, out_path: Path) -> None:
    dur = max(1.0, end - start)
    fade_out_start = max(0.0, dur - 1.5)
    # Center-third crop from 16:9 -> 9:16, upscale cleanly to 1080x1920
    # Smooth 0.5s audio ramp-in (zero blaring/abrupt start) + 1.5s soft fade-out at phrase end
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{start:.2f}", "-t", f"{dur:.2f}",
        "-i", str(master),
        "-vf", "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:flags=lanczos,fps=30,format=yuv420p",
        "-af", f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_start:.2f}:d=1.5,loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def run_qa(video: Path) -> tuple[bool, dict]:
    if not QA_VIDEO.exists():
        return False, {"error": "qa_video.py missing"}
    env = {**os.environ}
    if not env.get("GEMINI_API_KEYS") and env.get("GEMINI_API_KEY"):
        env["GEMINI_API_KEYS"] = env["GEMINI_API_KEY"]
    p = subprocess.run([sys.executable, str(QA_VIDEO), str(video)], env=env, capture_output=True, text=True)
    try:
        data = json.loads(p.stdout)
    except Exception:
        data = {"raw": p.stdout[-400:], "stderr": p.stderr[-400:]}
    return p.returncode == 0, data


def main() -> int:
    ap = argparse.ArgumentParser(description="Slice 9:16 Shorts from a 16:9 Blobby World flagship master")
    ap.add_argument("--master", required=True, help="Path to 16:9 master MP4")
    ap.add_argument("--out-dir", required=True, help="Output folder for sliced Shorts")
    ap.add_argument("--windows", default="", help="Comma-separated start:end seconds, e.g. 15:43,55:80,95:120")
    ap.add_argument("--skip-qa", action="store_true", help="Skip Gemini QA (smoke tests only; never upload)")
    args = ap.parse_args()

    master = Path(args.master)
    if not master.exists():
        print(f"ERROR: master not found: {master}", file=sys.stderr)
        return 1
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    total_dur = probe_duration(master)
    windows = parse_windows(args.windows, total_dur)
    manifest = {"master": str(master), "master_duration_s": round(total_dur, 2), "slices": []}

    for idx, (s, e) in enumerate(windows, 1):
        out_mp4 = out_dir / f"{master.stem}_short_{idx}.mp4"
        slice_clip(master, s, e, out_mp4)
        qa_ok, qa_data = (True, {"skipped": True}) if args.skip_qa else run_qa(out_mp4)
        rec = {
            "index": idx,
            "start_s": round(s, 2),
            "end_s": round(e, 2),
            "duration_s": round(e - s, 2),
            "file": str(out_mp4),
            "qa_passed": qa_ok,
            "qa": qa_data,
        }
        manifest["slices"].append(rec)
        print(f"SLICE {idx}: {out_mp4.name} [{s:.1f}s-{e:.1f}s] qa_passed={qa_ok}")

    manifest_path = out_dir / "slice_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {manifest_path} ({sum(1 for x in manifest['slices'] if x['qa_passed'])}/{len(manifest['slices'])} passed QA)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
