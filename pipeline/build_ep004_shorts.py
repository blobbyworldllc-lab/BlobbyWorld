"""
Episode 4 Shorts Production Engine (Anti-Abrupt Hook & Toddler Context Architecture).

Solves the critical critique:
- Eliminates jarring, abrupt mid-sentence/mid-bar starts with high-intensity music and zero context.
- Every Short features:
  1. Musical Downbeat Alignment: Sliced strictly at the beginning of a musical/lyrical sentence.
  2. Gentle Audio Ingress: 0.3s micro fade-in / acrossfade with intro hook, eliminating audio slam.
  3. Visual Hook Context Banner (0.0s - 2.5s): Snappy toddler-friendly title card introducing the game.
  4. Dynamic Karaoke Subtitles (2.5s - end): Lyric action synchronization.
  5. Smooth Ending Fade: 0.8s audio/video fade out cleanly resolving before loop.
"""

import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent.parent
EP_FINAL = BASE / "pipeline" / "episodes" / "ep004" / "BlobbyWorld_Episode4_Final.mp4"
HOOK = BASE / "blobby_pipeline" / "assets" / "intro_snappy_hook.mp4"
SHORTS_OUT = BASE / "pipeline" / "shorts"
SHORTS_OUT.mkdir(parents=True, exist_ok=True)

FONT_PATH = "C\\:/Windows/Fonts/arialbd.ttf"

def ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)

def build_smooth_short(start_s, dur_s, title, context_banner, sub_text, out_name):
    print(f"\n[*] Processing Short: {title} ({out_name})...")
    print(f"    In-point: {start_s}s, Duration: {dur_s}s")
    raw_cut = SHORTS_OUT / f"raw_{out_name}"
    
    # 1. Video Filter: Vertical Crop (1080x1920) + Context Banner (0-2.5s) + Lyrics Subtitles (2.5s+) + 0.6s Fade-Out
    fade_out_st = max(0.0, dur_s - 0.6)
    
    vf = (
        "scale=-1:1920:flags=lanczos,crop=1080:1920:(in_w-1080)/2:0,setsar=1,fps=30,"
        # Hook context banner across first 2.5 seconds (MarginV=400, Yellow with black outline)
        f"drawtext=fontfile='{FONT_PATH}':text='{context_banner}':fontcolor=0xFFD700:fontsize=68:borderw=6:bordercolor=black:"
        f"x=(w-text_w)/2:y=h-420:enable='between(t,0,2.5)',"
        # Action lyrics across remainder of short
        f"drawtext=fontfile='{FONT_PATH}':text='{sub_text}':fontcolor=0x00FFFF:fontsize=62:borderw=5:bordercolor=black:"
        f"x=(w-text_w)/2:y=h-360:enable='gte(t,2.5)',"
        # Gentle video fade-out at tail
        f"fade=t=out:st={fade_out_st:.2f}:d=0.6"
    )
    
    # Audio Filter: 0.25s soft micro fade-in (anti-shock) + 0.6s soft fade-out
    af = f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.2f}:d=0.6"
    
    ff([
        "-ss", str(start_s), "-i", str(EP_FINAL),
        "-t", str(dur_s),
        "-vf", vf,
        "-af", af,
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "320k",
        str(raw_cut)
    ])
    
    # 2. Seamless Master Concat with 1.2s Snappy Brand Hook
    final_out = SHORTS_OUT / out_name
    
    # We use acrossfade on audio to blend hook audio and body audio seamlessly with zero click or slam
    # Hook is 1.2s. We acrossfade over 0.25s:
    # Hook length 1.2s, acrossfade duration 0.25s -> audio total is 1.2 + dur_s - 0.25
    # Video uses standard clean cut at 1.2s
    filter_complex = (
        "[0:v]settb=AVTB,setpts=PTS-STARTPTS[v0];"
        "[1:v]settb=AVTB,setpts=PTS-STARTPTS[v1];"
        "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
        "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
        "[v0][v1]concat=n=2:v=1:a=0[v];"
        "[a0][a1]acrossfade=d=0.25:c1=tri:c2=tri[a]"
    )
    
    ff([
        "-i", str(HOOK),
        "-i", str(raw_cut),
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "320k",
        "-movflags", "+faststart",
        str(final_out)
    ])
    
    if raw_cut.exists():
        raw_cut.unlink()
        
    print(f"✅ Successfully Built Short: {final_out}")
    return final_out

def main():
    # Short 1: Steer Left, Steer Right!
    # Master cut: Viv starts Verse 1 roll-call and gets in truck. Steer starts with "Viv is ready!" at 16.15s.
    # Total duration: 18.0s -> Full short ~19.0s.
    build_smooth_short(
        start_s=16.15,
        dur_s=18.0,
        title="Steer Left, Steer Right!",
        context_banner="CAN YOU STEER?",
        sub_text="STEER LEFT! STEER RIGHT!",
        out_name="short_ep4_steer_rescue.mp4"
    )

    # Short 2: Freeze Dance Challenge!
    # Master cut: Cross-dissolve into dance floor finishes at 92.8s. Downbeat of "Listen to the helpers... get ready to freeze!" starts right at 92.9s!
    # Freeze statue occurs at 102.0s, explosion/unfreeze at 104.5s.
    # Total duration: 15.0s -> ends at 107.9s on energetic high note.
    build_smooth_short(
        start_s=92.9,
        dur_s=15.0,
        title="Freeze Dance Challenge!",
        context_banner="STOP & FREEZE!",
        sub_text="DO NOT MOVE! STOP & FREEZE!",
        out_name="short_ep4_freeze_challenge.mp4"
    )

    # Short 3: Zoombot Drone Scout!
    # Master cut: Verse 2 begins cleanly with gentle ambulance and drone takeoff at 48.3s ("Mommy drives the ambulance... Zoombot scouts ahead!").
    # Zoombot quadcopter loop gag and scanner beam.
    # Total duration: 16.5s -> Full short ~17.5s.
    build_smooth_short(
        start_s=48.3,
        dur_s=16.5,
        title="Zoombot Drone Power!",
        context_banner="ZOOMBOT DRONE POWER!",
        sub_text="ZOOMBOT SCOUTS AHEAD!",
        out_name="short_ep4_zoombot_drone.mp4"
    )

if __name__ == "__main__":
    main()
