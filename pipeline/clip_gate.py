"""
Clip gate — Level 1 technical QA and the shared "qa_passed" assembly guard.

Two jobs, both fail closed:

1. technical_qa(video): cheap local checks run on every Muse clip BEFORE any
   vision-model call. Catches missing/corrupt files, wrong length, low
   resolution, black clips and frozen (static) clips. No API, no credits.

2. require_qa_passed(beat_ids): the guard every assembler must call before it
   touches a clip. A beat counts only if its queue/approved/ record says
   status == "qa_passed" and its video_file exists. Anything else blocks the
   whole assembly. This generalises the guard in assemble_ep003.py so that
   new assemblers cannot repeat the ep003-ep006 bypass documented in
   Claude_Production_System/00_AUDIT/QA_FALSE_PASS_ROOT_CAUSE.md.

Verdicts: "pass", "fail" (clear-cut defect, regenerate), or
"needs_manual_review" (the check itself could not run). Never "pass" by default.

Usage:
  python pipeline/clip_gate.py pipeline/downloads/ep007_beat_03.mp4
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from paths import QUEUE_APPROVED  # noqa: E402

REQUIRED_STATUS = "qa_passed"
# Who may stand behind a qa_passed verdict: a vision-capable model, or a
# human approval. A pass with no named judge blocks assembly (ep007: flawed
# shots were approved while the checker was a blind text fallback).
VISION_JUDGES = ("claude_code", "gemini", "anthropic_api")


def judge_problem(beat: dict) -> str | None:
    """Why a qa_passed record may not be trusted, or None. One rule for the
    assembly guard and the readiness report, so they can never disagree."""
    if beat.get("judged_by") in VISION_JUDGES or beat.get("approved_by") == "human":
        return None
    return (f"qa_passed but no valid judge (judged_by={beat.get('judged_by')!r}); "
            "re-run vision QA")

# Defaults match Muse's fixed ~10 s clips. config.json's
# qa.technical block overrides any of them.
DEFAULTS = {
    "min_seconds": 8.0,
    "max_seconds": 12.0,
    "duration_tolerance": 1.0,
    "min_width": 1200,
    "min_height": 640,
    "sample_frames": 8,
    "black_luma_max": 12.0,     # mean luma (0-255) below this = black frame
    "max_black_fraction": 0.25,  # more than this share of black samples = fail
    # Largest mean abs luma change between consecutive samples. Measured: a
    # frozen clip scores 0.0-0.08 (even with grain); a very slow drift 0.49;
    # a slow Ken Burns zoom ~4.9. 0.25 rejects stalls but keeps calm scenes.
    "frozen_diff_max": 0.25,
    "timeout_seconds": 60,
}

PROBE_W, PROBE_H = 160, 90  # tiny frames are enough for luma/motion stats


class QAGateBlocked(Exception):
    """Raised when any beat an assembly needs has not passed QA."""


def _settings(overrides: dict | None) -> dict:
    s = dict(DEFAULTS)
    if overrides:
        s.update({k: v for k, v in overrides.items() if k in DEFAULTS})
    return s


def probe(video: Path, timeout: int) -> dict:
    """Return {width, height, fps, duration} from ffprobe. Raises on failure."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,avg_frame_rate:format=duration",
         "-of", "json", str(video)],
        capture_output=True, text=True, timeout=timeout,
    )
    if out.returncode != 0:
        raise ValueError(out.stderr.strip() or "ffprobe returned non-zero")
    data = json.loads(out.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise ValueError("no video stream")
    st = streams[0]
    num, _, den = (st.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    return {
        "width": int(st.get("width") or 0),
        "height": int(st.get("height") or 0),
        "fps": fps,
        "duration": float((data.get("format") or {}).get("duration") or 0.0),
    }


def sample_frames(video: Path, duration: float, count: int, timeout: int) -> np.ndarray:
    """Decode `count` evenly spaced grayscale frames as a (count, H, W) array."""
    frames = []
    for i in range(count):
        t = duration * (i + 0.5) / count
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
             "-frames:v", "1", "-vf", f"scale={PROBE_W}:{PROBE_H},format=gray",
             "-f", "rawvideo", "-"],
            capture_output=True, timeout=timeout,
        )
        if out.returncode != 0 or len(out.stdout) != PROBE_W * PROBE_H:
            raise ValueError(f"could not decode frame at {t:.2f}s")
        frames.append(np.frombuffer(out.stdout, dtype=np.uint8).reshape(PROBE_H, PROBE_W))
    return np.stack(frames).astype(np.float32)


def technical_qa(video: Path, overrides: dict | None = None,
                 expected_seconds: float | None = None) -> tuple[str, list[str]]:
    """Level 1 QA. Returns (verdict, issues)."""
    s = _settings(overrides)
    video = Path(video)

    if not video.exists():
        return "fail", [f"file missing: {video}"]
    if video.stat().st_size == 0:
        return "fail", ["file is empty (0 bytes)"]

    try:
        info = probe(video, s["timeout_seconds"])
    except subprocess.TimeoutExpired:
        return "needs_manual_review", ["ffprobe timed out"]
    except FileNotFoundError:
        return "needs_manual_review", ["ffprobe not installed / not on PATH"]
    except (ValueError, json.JSONDecodeError) as e:
        return "fail", [f"not a readable video: {e}"]

    issues = []
    if expected_seconds:
        lo = expected_seconds - s["duration_tolerance"]
        hi = expected_seconds + s["duration_tolerance"]
    else:
        lo = s["min_seconds"] - s["duration_tolerance"]
        hi = s["max_seconds"] + s["duration_tolerance"]
    if not lo <= info["duration"] <= hi:
        issues.append(f"duration {info['duration']:.1f}s outside {lo:.1f}-{hi:.1f}s")
    if info["width"] < s["min_width"] or info["height"] < s["min_height"]:
        issues.append(f"resolution {info['width']}x{info['height']} below "
                      f"{s['min_width']}x{s['min_height']}")
    if info["fps"] <= 0:
        issues.append("frame rate is 0 / unknown")
    if info["duration"] <= 0:
        return "fail", issues or ["duration is 0"]

    try:
        frames = sample_frames(video, info["duration"], s["sample_frames"], s["timeout_seconds"])
    except subprocess.TimeoutExpired:
        return "needs_manual_review", issues + ["frame decode timed out"]
    except ValueError as e:
        return "fail", issues + [str(e)]

    luma = frames.mean(axis=(1, 2))
    black_share = float((luma < s["black_luma_max"]).mean())
    if black_share > s["max_black_fraction"]:
        issues.append(f"{black_share:.0%} of sampled frames are black")

    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2)) if len(frames) > 1 else np.zeros(1)
    motion = float(diffs.max())
    if motion < s["frozen_diff_max"]:
        issues.append(f"clip looks frozen (max frame change {motion:.2f})")

    return ("fail", issues) if issues else ("pass", [])


def require_qa_passed(beat_ids, approved_dir: Path | None = None) -> list[Path]:
    """Return the video_file for each beat, in order, or raise QAGateBlocked.

    Fails closed: missing record, unreadable JSON, any status other than
    exactly "qa_passed", or a missing/nonexistent video_file all block."""
    approved_dir = Path(approved_dir or QUEUE_APPROVED)
    blocked, clips = [], []
    for beat_id in beat_ids:
        f = approved_dir / f"{beat_id}.json"
        if not f.exists():
            blocked.append((beat_id, "no queue/approved record"))
            continue
        try:
            beat = json.loads(f.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, OSError) as e:
            blocked.append((beat_id, f"unreadable record ({e})"))
            continue
        status = beat.get("status")
        if status != REQUIRED_STATUS:
            blocked.append((beat_id, f"status={status!r}"))
            continue
        problem = judge_problem(beat)
        if problem:
            blocked.append((beat_id, problem))
            continue
        video = beat.get("video_file")
        if not video or not Path(video).exists():
            blocked.append((beat_id, f"video_file missing ({video!r})"))
            continue
        clips.append(Path(video))

    if blocked:
        detail = "\n".join(f"  - {b}: {why}" for b, why in blocked)
        raise QAGateBlocked(
            f"QA GATE BLOCKED: {len(blocked)} of {len(list(beat_ids))} beat(s) are not "
            f"ready. Nothing was assembled.\n{detail}")
    return clips


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    config = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    worst = 0
    for arg in sys.argv[1:]:
        verdict, issues = technical_qa(Path(arg), config.get("qa", {}).get("technical"))
        print(f"{verdict.upper():20s} {arg}" + "".join(f"\n    - {i}" for i in issues))
        worst = max(worst, {"pass": 0, "needs_manual_review": 1, "fail": 2}[verdict])
    sys.exit(worst)


if __name__ == "__main__":
    main()
