"""
Blobby World Automated Content Pipeline - Orchestrator

Router-Worker flow:
  1. creative_director.py  (Fable 5 API)      master script
  2. timeline_parser.py    (local)            timestamped beats + Kling prompts
  3. token_qa_gate.py      (local)            budget + complexity + originality gate
  4. [Claude Cowork]       (Chrome UI)        reads queue/approved, drives klingai.com,
                                              downloads MP4s to pipeline/downloads/
  5. qa_vision.py          (FFmpeg + Fable 5) keyframe consistency check / retry loop
  6. compile + seo_publisher.py (local)       final 4K MP4 + upload package

Usage:
  python pipeline/run_pipeline.py --episode ep001 --idea "Blobby counts clouds"
  python pipeline/run_pipeline.py --episode ep001 --compile   (after clips pass QA)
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
    """Concatenate QA-passed clips in beat order, upscale to 4K."""
    ep_dir = EPISODES / episode
    beats = sorted(APPROVED.glob(f"{episode}_beat_*.json"))
    if not beats:
        print("No beats found for episode.")
        return False

    clips = []
    unchecked = []
    for f in beats:
        beat = json.loads(f.read_text(encoding="utf-8-sig"))
        status = beat.get("status")
        video_file = beat.get("video_file")
        if status != "qa_passed" or not video_file or not Path(video_file).exists():
            unchecked.append((beat.get("beat_id", f.stem), status))
        else:
            clips.append(Path(video_file))

    if unchecked:
        reasons = ", ".join(f"{b} ({s})" for b, s in unchecked)
        msg = f"Refusing to compile: {len(unchecked)} shots not qa_passed: {reasons}"
        print(msg)
        raise RuntimeError(msg)

    if not clips:
        print("No QA-passed clips to compile yet.")
        return False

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


def run_episode(episode: str, idea: str = None, compile_flag: bool = False, skip_generate: bool = False):
    """Create episode directory and manage pipeline flow via EPISODES path."""
    ep_dir = EPISODES / episode
    ep_dir.mkdir(parents=True, exist_ok=True)

    if compile_flag:
        stage_compile(episode)
        from seo_publisher import build_package
        script_file = ep_dir / "master_script.json"
        if script_file.exists():
            script = json.loads(script_file.read_text(encoding="utf-8-sig"))
            package = build_package(script)
            out = ep_dir / "upload_package.json"
            out.write_text(json.dumps(package, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"Upload package: {out}")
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
    ap.add_argument("--skip-generate", action="store_true",
                    help="master_script.json already exists")
    args = ap.parse_args()

    sys.path.insert(0, str(BASE))

    run_episode(
        episode=args.episode,
        idea=args.idea,
        compile_flag=args.compile,
        skip_generate=args.skip_generate
    )


if __name__ == "__main__":
    main()
