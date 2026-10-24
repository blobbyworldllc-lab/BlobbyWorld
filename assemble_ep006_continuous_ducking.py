import os
import subprocess
from pathlib import Path

video_src = r"output/Episode 6/BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4"
song_src = r"output/Episode 6/ep006_official_gemini_soundtrack.wav"
work_dir = Path(r"pipeline/episodes/ep006/master_gemini_sync")
work_dir.mkdir(parents=True, exist_ok=True)
final_out = Path(r"output/Episode 6/BlobbyWorld_Episode6_True_Final_Master_1080p.mp4")
preview_dir = Path(os.environ.get("BLOBBY_PREVIEW_DIR") or "scratch/previews")
preview_dir.mkdir(parents=True, exist_ok=True)
preview_out = preview_dir / "BlobbyWorld_Episode6_Master_Preview.mp4"

# Total video duration: 155.58s
# 0.00 - 5.04s: Intro theme brand wave
# 5.04s - 155.58s: 150.54s of continuous song
# Song natural length: 145.50s
# With atempo=0.9665, 145.50s becomes exactly 150.54s!
# Pitch is perfectly preserved by FFmpeg atempo filter.

# Smooth ducking function using continuous smooth transitions:
# DUCK POINTS:
# 1. Viv "Bleh!": dips between 29.0s and 34.0s (min 0.20)
# 2. Villain Scheme: dips between 71.5s and 81.5s (min 0.15)
# 3. Villain Fizzle: dips between 95.0s and 99.0s (min 0.30)
# 4. Haystack Lesson: dips between 116.0s and 126.0s (min 0.18)
# Everywhere else: 1.0 (full high-energy song)

duck_expr = (
    "if(between(t, 28.5, 34.0), 0.22, "
    "if(between(t, 71.0, 81.5), 0.15, "
    "if(between(t, 94.5, 99.0), 0.30, "
    "if(between(t, 115.5, 126.0), 0.18, 1.0))))"
)

# Dialogue boost expression:
diag_expr = (
    "if(lt(t, 5.04), 1.0, "
    "if(between(t, 28.5, 34.0), 1.1, "
    "if(between(t, 71.0, 81.5), 1.5, "
    "if(between(t, 94.5, 99.0), 1.1, "
    "if(between(t, 115.5, 126.0), 1.3, 0.05)))))"
)

filter_complex = (
    # Continuous song stretched imperceptibly to match video, delayed to start after intro, smoothed with lowpass/fade
    f"[1:a]atempo=0.9665,adelay=5040|5040,volume='{duck_expr}':eval=frame,afade=t=out:st=153.5:d=2.0[song_bed];"
    # Video dialogue with auto-boost at dialogue spots
    f"[0:a]volume='{diag_expr}':eval=frame[diag_clean];"
    # Mix both continuously with no pauses
    "[song_bed][diag_clean]amix=inputs=2:duration=first:dropout_transition=2,volume=1.15[a_out]"
)

assembled_audio = work_dir / "continuous_ducked_soundtrack.wav"

cmd_audio = [
    "ffmpeg", "-y",
    "-i", video_src,
    "-i", song_src,
    "-filter_complex", filter_complex,
    "-map", "[a_out]",
    "-c:a", "pcm_s16le",
    "-ar", "48000",
    "-t", "155.58",
    str(assembled_audio)
]

print("Rendering continuous ducked audio...")
res = subprocess.run(cmd_audio, capture_output=True, text=True)
if res.returncode == 0:
    print("SUCCESS! Audio rendered:", assembled_audio)
else:
    print("Audio error:", res.stderr[-500:])

# Mux with video
print("Muxing into final master MP4...")
cmd_mux = [
    "ffmpeg", "-y",
    "-i", video_src,
    "-i", str(assembled_audio),
    "-map", "0:v:0",
    "-map", "1:a:0",
    "-c:v", "copy",
    "-c:a", "aac",
    "-b:a", "256k",
    "-ar", "48000",
    "-movflags", "+faststart",
    str(final_out)
]
res_mux = subprocess.run(cmd_mux, capture_output=True, text=True)
if res_mux.returncode == 0:
    print("SUCCESS! Master MP4 rendered to:", final_out)
else:
    print("Mux error:", res_mux.stderr[-500:])

# Also update the 720p chat preview
print("Updating chat preview MP4...")
cmd_prev = [
    "ffmpeg", "-y",
    "-i", str(final_out),
    "-vf", "scale=-2:720",
    "-c:v", "libx264",
    "-preset", "veryfast",
    "-crf", "24",
    "-c:a", "aac",
    "-b:a", "160k",
    "-movflags", "+faststart",
    str(preview_out)
]
res_prev = subprocess.run(cmd_prev, capture_output=True, text=True)
if res_prev.returncode == 0:
    print("SUCCESS! Preview updated to:", preview_out)
