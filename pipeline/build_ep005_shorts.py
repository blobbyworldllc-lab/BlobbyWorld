"""
build_ep005_shorts.py — Extract the 3 High-Retention Vertical Shorts for Episode 5.
===================================================================================
Formula for 1M+ Views:
1. 9:16 Vertical Framing (1080x1920) with blurred background hybrid presentation
   keeping full 16:9 car stunts, Roombas, and obstacles 100% visible with zero cutoffs.
2. 1.2s Snappy Brand Hook (intro_snappy_hook.mp4) with 0.25s acrossfade.
3. Upper-Third Context Banner (0.0s - 2.5s) giving instant game/action context.
4. Lower-Third Yellow Karaoke Subtitles (MarginV=360), completely clear of faces and Shorts UI.
5. Gentle 0.6s tail resolution fade-out (anti-abrupt cut).
"""

import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent.parent
EP_FINAL = BASE / "pipeline" / "episodes" / "ep005" / "Episode_5_Master_Cut_True_Director_Cut.mp4"
HOOK = BASE / "blobby_pipeline" / "assets" / "intro_snappy_hook.mp4"
SHORTS_OUT = BASE / "pipeline" / "shorts"
SHORTS_OUT.mkdir(parents=True, exist_ok=True)

FONT_PATH = "C\\:/Windows/Fonts/arialbd.ttf"

def ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)

def build_ep5_short(start_s, dur_s, title, context_banner, sub_text, out_name):
    print(f"\n[*] Processing Short: {title} ({out_name})...")
    print(f"    In-point: {start_s}s, Duration: {dur_s}s")
    raw_cut = SHORTS_OUT / f"raw_{out_name}"
    
    fade_out_st = max(0.0, dur_s - 0.6)
    
    # Cinematic Hybrid Blurred Backdrop (16:9 full action centered with blurred vertical extension)
    # Upper-third context banner at y=450, lower-third yellow karaoke text at y=1420
    filter_complex = (
        "[0:v]scale=1080:608:flags=lanczos[fg];"
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
        "[bg][fg]overlay=0:(1920-608)/2[v];"
        f"[v]drawtext=fontfile='{FONT_PATH}':text='{context_banner}':fontcolor=0xFFD700:fontsize=72:borderw=6:bordercolor=black:"
        f"x=(w-text_w)/2:y=450:enable='between(t,0,2.5)',"
        f"drawtext=fontfile='{FONT_PATH}':text='{sub_text}':fontcolor=0x00FFFF:fontsize=64:borderw=5:bordercolor=black:"
        f"x=(w-text_w)/2:y=1420:enable='gte(t,2.5)',"
        f"fade=t=out:st={fade_out_st:.2f}:d=0.6[vout]"
    )
    
    # Audio Filter: 0.25s soft micro fade-in + 0.6s soft fade-out
    af = f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.2f}:d=0.6"
    
    ff([
        "-ss", str(start_s), "-i", str(EP_FINAL),
        "-t", str(dur_s),
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "0:a:0",
        "-af", af,
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "320k",
        str(raw_cut)
    ])
    
    # Master Concat with 1.2s Snappy Brand Hook
    final_out = SHORTS_OUT / out_name
    filter_complex_concat = (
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
        "-filter_complex", filter_complex_concat,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "320k",
        str(final_out)
    ])
    
    if raw_cut.exists():
        raw_cut.unlink()
        
    print(f"✅ Generated Short: {final_out}")

def main():
    print("=========================================================================")
    print("Blobby World Ep 05: Extracting 3 Viral Shorts (1M+ Formula)")
    print("=========================================================================")
    
    # Short 1: Green Light Launch & Monster Truck Backflip (26.38s - 45.38s, 19.0s)
    build_ep5_short(
        start_s=26.38,
        dur_s=19.0,
        title="Ready Set Go! 🏎️💨 Robot Race Launch & Backflip",
        context_banner="READY... SET... GO!",
        sub_text="VROOM VROOM! READY TO ROLL!",
        out_name="short_ep5_race_launch.mp4"
    )
    
    # Short 2: Giant Gold Trophy Dome Crash (104.0s - 123.0s, 19.0s)
    build_ep5_short(
        start_s=104.0,
        dur_s=19.0,
        title="Oops, We Won! 🏆 Giant Gold Cup Crash!",
        context_banner="OOPS! WE WON!",
        sub_text="WE CRASHED RIGHT INTO IT!",
        out_name="short_ep5_trophy_crash.mp4"
    )
    
    # Short 3: Pop-Out Rocket Wings Flying Finale (138.0s - 157.0s, 19.0s)
    build_ep5_short(
        start_s=138.0,
        dur_s=19.0,
        title="Can Race Cars Fly? 🚀 Pop-Out Rocket Wings!",
        context_banner="CAN RACE CARS FLY?",
        sub_text="ZOOMING AWAY INTO BRIGHT DAY!",
        out_name="short_ep5_rocket_flight.mp4"
    )
    
    print("\n=========================================================================")
    print("ALL 3 EPISODE 5 SHORTS GENERATED SUCCESSFULLY!")
    print("=========================================================================")

if __name__ == "__main__":
    main()
