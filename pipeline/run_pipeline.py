"""
Blobby World Automated Content Pipeline - Orchestrator

Router-Worker flow:
  1. creative_director.py  (Fable 5 API)      master script
  2. timeline_parser.py    (local)            timestamped beats + clip prompts
  3. token_qa_gate.py      (local)            budget + complexity + originality gate
  4. muse_bridge.py        (Muse file queue)  one job per shot, chained by snapshot_id,
                                              takes land in pipeline/downloads/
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


def stage_generate(episode: str, idea: str):
    from creative_director import generate_master_script, save_master_script
    script = generate_master_script(episode, idea)
    print(f"Saved: {save_master_script(script)}")


def stage_parse_and_gate(episode: str):
    from timeline_parser import parse_episode
    from token_qa_gate import run_gate
    parse_episode(episode)
    run_gate(episode)


def stage_story_review(episode: str):
    """Story flow gate: reject an illogical or hard-to-follow script before
    any prompt is built or any Muse token is spent."""
    from story_lint import lint_episode
    result = lint_episode(episode)
    for w in result["warnings"]:
        print(f"WARNING {w}")
    if result["errors"]:
        raise SystemExit(
            f"Story gate FAILED ({len(result['errors'])} errors). Rewrite the script "
            f"(episodes/{episode}/story_review.json lists every problem):\n  - "
            + "\n  - ".join(result["errors"]))
    print("Story gate PASSED")

    # AI story editor: hook, clarity, logic, comedy, characters, stakes,
    # payoff, freshness. Rewrites the script with its notes until it passes.
    import story_review
    from creative_director import revise_master_script
    ep_dir = BASE / "episodes" / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    try:
        script, review, history = story_review.review_and_revise(
            episode, script, revise=revise_master_script)
    except story_review.ReviewUnavailable as e:
        raise SystemExit(f"AI story review could not run ({e}); re-run when your plan's "
                         "usage resets. The script is not passed until it's reviewed.")
    (ep_dir / "master_script.json").write_text(
        json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    (ep_dir / "story_ai_review.json").write_text(
        json.dumps({**review, "history": history}, indent=2, ensure_ascii=False), encoding="utf-8")
    scores = ", ".join(f"{k} {v}" for k, v in review["scores"].items())
    if review["verdict"] != "pass":
        raise SystemExit(f"AI story review FAILED after revisions ({scores}). Notes in "
                         f"episodes/{episode}/story_ai_review.json; try a stronger idea.")
    print(f"AI story review PASSED ({scores})")


def stage_compile(episode: str):
    """Concatenate clips in beat order, upscale to 4K.

    Fails closed: every beat of the episode must be qa_passed with an existing
    video_file. Previously this compiled whatever subset had passed and
    silently dropped the rest, which can ship an episode with missing beats."""
    from clip_gate import require_qa_passed
    ep_dir = BASE / "episodes" / episode
    beat_ids = [f.stem for f in sorted(APPROVED.glob(f"{episode}_beat_*.json"))]
    if not beat_ids:
        raise SystemExit(f"No beats found for {episode} in {APPROVED}")
    clips = require_qa_passed(beat_ids, APPROVED)  # raises QAGateBlocked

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
    return out


def stage_package(episode: str):
    from seo_publisher import build_package
    script = json.loads((BASE / "episodes" / episode / "master_script.json")
                        .read_text(encoding="utf-8-sig"))
    package = build_package(script)
    out = BASE / "episodes" / episode / "upload_package.json"
    out.write_text(json.dumps(package, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Upload package: {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--idea")
    ap.add_argument("--compile", action="store_true")
    ap.add_argument("--skip-generate", action="store_true",
                    help="master_script.json already exists")
    ap.add_argument("--status", action="store_true",
                    help="print the episode's stage status and exit")
    args = ap.parse_args()

    sys.path.insert(0, str(BASE))
    from episode_state import EpisodeState
    state = EpisodeState(args.episode)

    if args.status:
        print(state.summary())
        return

    if args.compile:
        with state.stage("assemble"):
            stage_compile(args.episode)
        with state.stage("package"):
            stage_package(args.episode)
        return

    if not args.skip_generate:
        if not args.idea:
            ap.error("--idea is required unless --skip-generate")
        with state.stage("script", note=args.idea):
            stage_generate(args.episode, args.idea)

    with state.stage("script_review"):
        stage_story_review(args.episode)
    with state.stage("parse_gate"):
        stage_parse_and_gate(args.episode)
    print(f"\nNext: python pipeline/muse_bridge.py run --episode {args.episode}  "
          "(generates every shot through the Muse bridge with QA), then --compile.")
    print(state.summary())


if __name__ == "__main__":
    main()
