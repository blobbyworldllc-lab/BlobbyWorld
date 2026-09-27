"""
Blobby World — Complete Video Generation System

Usage:
  python main.py --idea "Blobby helps Wobble feel better when she is sad"
  python main.py --idea "Blobby learns colors" --audio my_song.mp3 --confirm_copyright
  python main.py --feedback "Make slower, more butterflies" --storyboard storyboards/ep_v1.json
  python main.py --check
"""

import argparse
import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Force UTF-8 output on Windows (avoids UnicodeEncodeError with → × — etc.)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _banner(idea: str):
    print("\n" + "=" * 60)
    print("  BLOBBY WORLD — VIDEO GENERATION SYSTEM")
    print("=" * 60)
    print(f"  Idea    : {idea[:70]}")
    print(f"  Started : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)


async def generate_episode(user_idea: str, audio_input: str = None,
                            confirm_copyright: bool = False):
    """Workflow 1: Text idea → Complete 4K episode."""
    _banner(user_idea)

    from idea_to_screenplay import idea_to_storyboard, save_storyboard
    from generator import (ensure_all_dirs, generate_all_assets,
                            run_syntax_check)
    from youtube_standards_checker import check_before_render, run_live_check
    from safety.content_checker import run_all_safety_checks
    from safety.layout_validator import validate_episode_layout
    from viral_formula.database import validate_viral_formula
    from renderer.assembler import assemble_final_video
    from subtitles.generator import generate_srt, burn_subtitles
    from branding.watermark import add_watermark
    from config import OUTPUT_DIR, SIGNATURE_IMAGE

    # Optional audio input
    user_audio = None
    if audio_input:
        from audio.input_handler import process_user_audio_input
        print(f"\n Processing audio input: {audio_input}")
        user_audio = process_user_audio_input(audio_input, confirm_copyright)
        if not user_audio["success"]:
            print(f" Audio rejected: {user_audio['reason']}")
            return None
        print(f"   Audio accepted ({user_audio['duration_s']:.1f}s)")

    # Step 0 — Live YouTube standards check (HARD RULE: always before render)
    print("\n Step 0: Checking live YouTube standards...")
    run_live_check()

    # Step 1 — Screenplay
    print("\n Step 1: Generating screenplay...")
    storyboard = idea_to_storyboard(user_idea)
    if user_audio:
        storyboard["user_audio"] = user_audio

    # Step 2 — Viral formula
    print("\n Step 2: Viral formula check...")
    vf = validate_viral_formula(storyboard)
    if not vf["valid"]:
        print(f"   Missing: {vf['missing']}")
    else:
        print(f"   All 12 viral ingredients present ({vf['score']})")

    # Step 3 — Content safety (runs BEFORE standards gate so the flag is set)
    print("\n Step 3: Content safety gate...")
    safety = run_all_safety_checks(storyboard)
    if not safety["overall_safe"]:
        print(" BLOCKED: Unsafe content detected")
        for issue in safety["all_issues"]:
            if issue.get("severity") == "block":
                print(f"   {issue.get('suggestion', '')}")
        return None
    storyboard["safety_check_passed"] = True
    print("   Content safety passed")

    # Step 2b — YouTube standards compliance gate (after safety so flag is set)
    print("\n Step 2b: YouTube standards compliance check...")
    standards_ok = check_before_render(storyboard)
    if not standards_ok:
        print(" BLOCKED: YouTube standards compliance failed. Fix issues above.")
        return None

    # Step 4 — Layout validation
    print("\n Step 4: Layout validation...")
    layout = validate_episode_layout(storyboard)
    if not layout["layout_valid"]:
        print("   Layout issues found (non-blocking — will auto-fix):")
        for iss in layout["issues"][:5]:
            print(f"   - {iss['issue']}")
    storyboard["layout_check_passed"] = True
    print("   Layout validated")

    # Step 5 — Save storyboard
    ep_id   = storyboard["episode_id"]
    sb_path = f"storyboards/{ep_id}_v1.json"
    save_storyboard(storyboard, sb_path)
    print(f"\n Storyboard: {sb_path}")

    # Step 6 — Generate all assets
    print("\n Step 5: Generating all assets (audio + 4K video)...")
    ensure_all_dirs()
    updated = await generate_all_assets(storyboard)

    # Step 7 — Assemble
    print("\n Step 6: Assembling final 4K video...")
    all_timing = []
    for scene in updated["scenes"]:
        all_timing.extend(scene["assets"].get("timing_data", []))

    output_path = str(OUTPUT_DIR / f"{ep_id}_v1_4K.mp4")
    srt_path    = str(OUTPUT_DIR / f"{ep_id}_v1.srt")

    raw_video  = assemble_final_video(updated)
    generate_srt(all_timing, srt_path)
    with_subs  = burn_subtitles(raw_video, all_timing)
    final      = add_watermark(with_subs, str(SIGNATURE_IMAGE))

    # Step 8 — Export 4K
    print(f"\n Step 7: Exporting 4K MP4...")
    final.write_videofile(
        output_path,
        fps=30,
        codec="libx264",
        audio_codec="aac",
        audio_bitrate="320k",
        threads=8,
        preset="slow",
        ffmpeg_params=["-crf", "18"],
        logger=None,
    )

    total_dur = sum(s.get("duration_seconds", 0) for s in updated["scenes"])
    print(f"\n{'='*60}")
    print(f"  EPISODE COMPLETE!")
    print(f"  Video     : {output_path}")
    print(f"  Subtitles : {srt_path}")
    print(f"  Duration  : {total_dur//60}m {total_dur%60}s")
    print(f"  Resolution: 4K UHD (3840x2160 @ 30fps)")
    print(f"  Signature : embedded throughout")
    print(f"{'='*60}\n")
    return output_path


async def apply_feedback(feedback: str, sb_path: str):
    """Workflow 2: Feedback → Patched video (never full re-render)."""
    from feedback_processor import process_feedback
    new_path = await process_feedback(feedback, sb_path)
    print(f"\n Updated video: {new_path}")
    return new_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Blobby World Video Generator")
    parser.add_argument("--idea",              help="Text idea for the episode")
    parser.add_argument("--audio",             help="Optional audio/video file to incorporate")
    parser.add_argument("--confirm_copyright", action="store_true",
                        help="Confirm you own the rights to the provided audio")
    parser.add_argument("--feedback",          help="Feedback to apply to existing episode")
    parser.add_argument("--storyboard",        help="Path to storyboard.json")
    parser.add_argument("--check",             action="store_true",
                        help="Run dependency/setup check only")
    args = parser.parse_args()

    if args.check:
        from generator import run_syntax_check
        ok = run_syntax_check()
        sys.exit(0 if ok else 1)

    elif args.feedback and args.storyboard:
        asyncio.run(apply_feedback(args.feedback, args.storyboard))

    elif args.idea:
        asyncio.run(generate_episode(
            args.idea,
            audio_input=args.audio,
            confirm_copyright=args.confirm_copyright,
        ))

    else:
        parser.print_help()
        print("\n Examples:")
        print('  python main.py --idea "Blobby learns to share his toys"')
        print('  python main.py --check')
        print('  python main.py --feedback "Make song slower" --storyboard storyboards/ep_xxx_v1.json')
