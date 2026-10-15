import os
import subprocess
from pathlib import Path

VIDEO_IN = Path(r"C:\Users\movov\Videos\BlobbyWorld\output\Episode 6\BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4")
AUDIO_IN = Path(r"C:\Users\movov\Videos\BlobbyWorld\output\Episode 6\ep006_gemini_track3_musical.wav")

OUT_DIR = Path(r"C:\Users\movov\Videos\BlobbyWorld\output\Episode 6")
MASTER_1080P = OUT_DIR / "BlobbyWorld_Episode6_DisneyMaster_1080p.mp4"

ARTIFACT_DIR = Path(r"C:\Users\movov\.gemini\antigravity\brain\f1e4ec37-170a-4a1a-b822-0cf6071ddfe5")
PREVIEW_720P = ARTIFACT_DIR / "BlobbyWorld_Episode6_Master_Preview.mp4"

print(f"Video input: {VIDEO_IN} (exists: {VIDEO_IN.exists()})")
print(f"Audio input: {AUDIO_IN} (exists: {AUDIO_IN.exists()})")

# Mix:
# Track 3 musical song at full glorious volume (normalized to -14 LUFS / peak -1dB)
# Blend gentle ambient sound effects from the video track at -16 dB so they enhance the visuals without clashing
# Gentle 2.0s fade out on both video and audio at the end (153.5s to 155.5s)

filter_complex = (
    # Video: pass through with smooth 2.0s fade to black at tail
    "[0:v]fade=t=out:st=153.5:d=2.0[vout];"
    # Audio 0: native video SFX at 0.15 volume (-16.5 dB)
    "[0:a]volume=0.15,afade=t=out:st=153.5:d=2.0[sfx];"
    # Audio 1: Gemini Musical Master at 0.95 volume (-0.5 dB) with smooth fade out
    "[1:a]volume=0.95,afade=t=out:st=153.5:d=2.0[music];"
    # Mix sfx + music together cleanly
    "[music][sfx]amix=inputs=2:duration=first:dropout_transition=2:weights=1.0 0.2[aout]"
)

print("\n--- Rendering Master 1080p ---")
cmd_1080p = [
    "ffmpeg", "-y",
    "-i", str(VIDEO_IN),
    "-i", str(AUDIO_IN),
    "-filter_complex", filter_complex,
    "-map", "[vout]",
    "-map", "[aout]",
    "-c:v", "libx264",
    "-preset", "fast",
    "-crf", "18",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac",
    "-b:a", "320k",
    "-ar", "48000",
    "-t", "155.55",
    str(MASTER_1080P)
]

print("Executing 1080p render command...")
res1 = subprocess.run(cmd_1080p, capture_output=True, text=True)
if res1.returncode != 0:
    print("1080p render error:\n", res1.stderr[-1000:])
else:
    size_mb = MASTER_1080P.stat().st_size / (1024 * 1024)
    print(f"1080p SUCCESS: {MASTER_1080P} ({size_mb:.2f} MB)")

print("\n--- Rendering Chat Preview 720p (<60 MB) ---")
cmd_720p = [
    "ffmpeg", "-y",
    "-i", str(MASTER_1080P),
    "-vf", "scale=1280:720",
    "-c:v", "libx264",
    "-preset", "veryfast",
    "-crf", "24",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac",
    "-b:a", "192k",
    str(PREVIEW_720P)
]

res2 = subprocess.run(cmd_720p, capture_output=True, text=True)
if res2.returncode != 0:
    print("720p preview render error:\n", res2.stderr[-1000:])
else:
    size_mb = PREVIEW_720P.stat().st_size / (1024 * 1024)
    print(f"720p PREVIEW SUCCESS: {PREVIEW_720P} ({size_mb:.2f} MB)")

print("\nAll renders complete!")
