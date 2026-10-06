import subprocess
from pathlib import Path

CLIPS = Path("pipeline/episodes/ep004/reference_assets/video_clips")
OUT = Path("pipeline/episodes/ep004/audit_frames")

# Extract 1 frame per 1s for Shot A and Shot E to see exact seconds
for name in ["Shot A.mp4", "Shot E.mp4", "Scene 3.mp4", "Scene 9.mp4", "Shot D.mp4"]:
    src = CLIPS / name
    prefix = src.stem.replace(" ", "_") + "_1s"
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-i", str(src),
        "-vf", "fps=1,scale=480:270",
        str(OUT / f"{prefix}_%02d.jpg")
    ]
    subprocess.run(cmd)

print("1s frame extraction complete.")
