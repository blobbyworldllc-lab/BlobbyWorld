"""
Build promotional vertical 9:16 Shorts (1080x1920) for Episode 4.

Short 1: "Steer Left, Steer Right! 🚒 Fire Truck Rescue Song" (Viv fire truck steering & bubble hose)
Short 2: "Freeze Dance Challenge! 🧊 Stop & Freeze!" (Dead-silence freeze challenge & unfreeze dance)
Short 3: "Zoombot Drone Power! 🚁 Rescue Team Scanner" (Zoombot quadcopter stunts & holographic portal scan)

Formula:
- 1080x1920 Vertical (9:16)
- 1.2s Snappy Hook ('blobby_pipeline/assets/intro_snappy_hook.mp4')
- High-contrast lower-third subtitles
- Direct link to full episode in description: https://youtu.be/ASQfyHN_K8U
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

def ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)

def build_short(start_s, dur_s, title, sub_text, out_name):
    print(f"[*] Building Short: {title} ({out_name})...")
    raw_cut = SHORTS_OUT / f"raw_{out_name}"
    
    # Extract vertical crop from master episode (center 1080x1920)
    # Master is 1920x1080, so scale to height 1920 (width 3413) and crop center 1080x1920
    vf_crop = (
        "scale=-1:1920:flags=lanczos,crop=1080:1920:(in_w-1080)/2:0,setsar=1,fps=30"
    )
    
    # Subtitle styling in lower third: MarginV=280, yellow bold text with black border
    font_path = "C\\:/Windows/Fonts/arialbd.ttf"
    draw_filter = (
        f"{vf_crop},"
        f"drawtext=fontfile='{font_path}':text='{sub_text}':fontcolor=0xFFEE00:fontsize=64:borderw=5:bordercolor=black:"
        f"x=(w-text_w)/2:y=h-360:enable='between(t,0,{dur_s})'"
    )
    
    ff([
        "-ss", str(start_s), "-i", str(EP_FINAL),
        "-t", str(dur_s),
        "-vf", draw_filter,
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "320k",
        str(raw_cut)
    ])
    
    # Concat Hook (1.2s) + Body Cut
    final_out = SHORTS_OUT / out_name
    filter_complex = (
        "[0:v]settb=AVTB,setpts=PTS-STARTPTS[v0];"
        "[1:v]settb=AVTB,setpts=PTS-STARTPTS[v1];"
        "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
        "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
        "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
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
        
    print(f"✅ Created Short: {final_out}")
    return final_out

def main():
    # Short 1: Steering & Hose (start 17.0s, dur 17.5s) -> 18.7s total
    build_short(
        start_s=17.0, dur_s=17.5,
        title="Steer Left, Steer Right!",
        sub_text="STEER LEFT! STEER RIGHT!",
        out_name="short_ep4_steer_rescue.mp4"
    )
    
    # Short 2: Freeze Dance Challenge (start 96.5s, dur 15.0s) -> 16.2s total
    build_short(
        start_s=96.5, dur_s=15.0,
        title="Freeze Dance Challenge!",
        sub_text="3... 2... 1... STOP AND FREEZE!",
        out_name="short_ep4_freeze_challenge.mp4"
    )
    
    # Short 3: Drone Scout Zoombot (start 51.0s, dur 16.0s) -> 17.2s total
    build_short(
        start_s=51.0, dur_s=16.0,
        title="Zoombot Drone Power!",
        sub_text="ZOOMBOT SCOUTS AHEAD!",
        out_name="short_ep4_zoombot_drone.mp4"
    )

if __name__ == "__main__":
    main()
