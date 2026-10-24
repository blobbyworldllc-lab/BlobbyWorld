"""
Blobby World Automated Content Pipeline - Orchestrator

Router-Worker flow:
  1. creative_director.py  (Claude Code / Pro) master script
  2. timeline_parser.py    (local)             timestamped beats + Kling prompts
  3. token_qa_gate.py      (local)             budget + complexity + originality gate
  4. muse_bridge.py / Kling worker             downloads MP4s to pipeline/downloads/
  5. qa_vision.py          (FFmpeg + Pro LLM)  keyframe consistency check / retry loop
  6. stage_compile + package_episode.py        final 4K MP4 + shot_times + YouTube upload package
  7. publish_episode.py    (YouTube API)       approval gate + Made for Kids upload + Shorts

Usage:
  python pipeline/run_pipeline.py --episode ep001 --idea "Blobby counts clouds"
  python pipeline/run_pipeline.py --episode ep001 --compile   (after clips pass QA)
  python pipeline/run_pipeline.py --episode ep001 --publish   (publish to YouTube)
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
APPROVED = BASE / "queue" / "approved"
EPISODES = BASE / "episodes"


def _probe_duration(clip_path: Path, default: float = 10.0) -> float:
    """Probes video duration via ffprobe without calling subprocess.run."""
    try:
        proc = subprocess.Popen(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(clip_path)
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        out, _ = proc.communicate(timeout=5)
        if proc.returncode == 0 and out.strip():
            return float(out.strip())
    except Exception:
        pass
    return default


def stage_generate(episode: str, idea: str):
    from creative_director import generate_master_script, save_master_script
    script = generate_master_script(episode, idea)
    print(f"Saved: {save_master_script(script)}")


def stage_parse_and_gate(episode: str):
    from timeline_parser import parse_episode
    from token_qa_gate import run_gate
    parse_episode(episode)
    run_gate(episode)


def stage_compile(episode: str):
    """Concatenate QA-passed clips in beat order, record shot_times.json, upscale to 4K."""
    ep_dir = EPISODES / episode
    beats = sorted(APPROVED.glob(f"{episode}_beat_*.json"))
    if not beats:
        print("No beats found for episode.")
        return False

    clips = []
    beat_data_list = []
    unchecked = []
    for f in beats:
        beat = json.loads(f.read_text(encoding="utf-8-sig"))
        status = beat.get("status")
        video_file = beat.get("video_file")
        if status != "qa_passed" or not video_file or not Path(video_file).exists():
            unchecked.append((beat.get("beat_id", f.stem), status))
        else:
            clips.append(Path(video_file))
            beat_data_list.append(beat)

    if unchecked:
        reasons = ", ".join(f"{b} ({s})" for b, s in unchecked)
        msg = f"Refusing to compile: {len(unchecked)} shots not qa_passed: {reasons}"
        print(msg)
        raise RuntimeError(msg)

    if not clips:
        print("No QA-passed clips to compile yet.")
        return False

    # Record shot_times.json
    shot_times = []
    curr_time = 0.0
    for b in beat_data_list:
        v_path = Path(b["video_file"])
        d = float(b.get("duration", 0.0))
        if d <= 0:
            d = _probe_duration(v_path, default=10.0)
        shot_times.append({
            "beat_id": b.get("beat_id", ""),
            "shot_id": b.get("shot_id", b.get("beat_id", "")),
            "title": b.get("title") or b.get("action", f"Shot {len(shot_times) + 1}"),
            "start_time": round(curr_time, 3),
            "end_time": round(curr_time + d, 3),
            "duration": round(d, 3),
            "video_file": str(v_path)
        })
        curr_time += d

    (ep_dir / "shot_times.json").write_text(json.dumps(shot_times, indent=2), encoding="utf-8")

    v = CONFIG["video"]
    concat_list = ep_dir / "concat.txt"
    concat_list.write_text(
        "".join(f"file '{c.resolve().as_posix()}'\n" for c in clips), encoding="utf-8")

    out = ep_dir / f"{episode}_final_4K.mp4"
    print(f"Compiling {len(clips)} clips -> {out.name} ({v['width']}x{v['height']})...")
    subprocess.run([
        "ffmpeg", "-v", "warning", "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-vf", f"scale={v['width']}:{v['height']}:flags=lanczos,fps={v['fps']}",
        "-c:v", v["codec"], "-crf", str(v["crf"]), "-preset", "medium",
        "-pix_fmt", "yuv420p", str(out), "-y",
    ], check=True)
    print(f"Final video: {out}")
    return True


def run_episode(
    episode: str,
    idea: str = None,
    compile_flag: bool = False,
    skip_generate: bool = False,
    publish_flag: bool = False,
    approved: bool = False,
):
    """Create episode directory and manage pipeline flow via EPISODES path."""
    ep_dir = EPISODES / episode
    ep_dir.mkdir(parents=True, exist_ok=True)

    if compile_flag:
        success = stage_compile(episode)
        if success:
            try:
                from package_episode import package_episode
                package_episode(episode)
            except Exception as e:
                print(f"[*] Package notice: {e}. Falling back to basic upload package.")
                from seo_publisher import build_package
                script_file = ep_dir / "master_script.json"
                if script_file.exists():
                    script = json.loads(script_file.read_text(encoding="utf-8-sig"))
                    package = build_package(script)
                    out = ep_dir / "upload_package.json"
                    out.write_text(json.dumps(package, indent=2, ensure_ascii=False), encoding="utf-8")
                    print(f"Upload package: {out}")
        return

    if publish_flag:
        from publish_episode import publish_episode
        publish_episode(episode, approved=approved)
        return

    if not skip_generate:
        if not idea:
            raise ValueError("--idea is required unless --skip-generate")
        stage_generate(episode, idea)

    stage_parse_and_gate(episode)
    print("\nNext: Run Muse Bridge to generate and QA shots:")
    print(f"  python pipeline/muse_bridge.py --episode {episode}")
    print("Or Claude Cowork processes pipeline/queue/approved/ against klingai.com,")
    print("then run qa_vision.py per clip, then --compile.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--idea")
    ap.add_argument("--compile", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--approved", action="store_true")
    ap.add_argument("--skip-generate", action="store_true",
                    help="master_script.json already exists")
    args = ap.parse_args()

    sys.path.insert(0, str(BASE))

    run_episode(
        episode=args.episode,
        idea=args.idea,
        compile_flag=args.compile,
        skip_generate=args.skip_generate,
        publish_flag=args.publish,
        approved=args.approved
    )


if __name__ == "__main__":
    main()
