import subprocess
import os
from pathlib import Path

ep_dir = Path(os.environ.get("BLOBBY_ROOT") or Path(__file__).resolve().parent) / "output" / "Episode 6"
video_src = ep_dir / "BlobbyWorld_Episode6_Master_Disney_Cut_1080p.mp4"
audio_src = ep_dir / "ep006_official_gemini_soundtrack.wav"
final_master = ep_dir / "BlobbyWorld_Episode6_Official_Gemini_Master_1080p.mp4"

# Audio duration is 145.50s, video is 143.616s
# We pad the video by 1.884s and apply video fade-to-black and audio fade-out
total_dur = 145.50
fade_start = 143.50
fade_dur = 2.00

cmd = [
    "ffmpeg", "-y",
    "-i", str(video_src),
    "-i", str(audio_src),
    "-filter_complex",
    f"[0:v]tpad=stop_mode=clone:stop_duration=1.9,fade=t=out:st={fade_start}:d={fade_dur}[v];"
    f"[1:a]afade=t=out:st={fade_start}:d={fade_dur}[a]",
    "-map", "[v]",
    "-map", "[a]",
    "-c:v", "libx264",
    "-pix_fmt", "yuv420p",
    "-preset", "medium",
    "-crf", "18",
    "-c:a", "aac",
    "-b:a", "256k",
    "-ar", "48000",
    "-t", str(total_dur),
    "-movflags", "+faststart",
    str(final_master)
]

print("Rendering final master...")
print(" ".join(cmd))
res = subprocess.run(cmd, capture_output=True, text=True)
if res.returncode == 0:
    print("SUCCESS! Rendered final master to:", final_master)
    print("File size:", final_master.stat().st_size)
else:
    print("Error rendering master:", res.stderr[-500:])
