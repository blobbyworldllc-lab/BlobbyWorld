import subprocess
from pathlib import Path

CLIPS = Path("pipeline/episodes/ep004/reference_assets/video_clips")
OUT = Path("pipeline/episodes/ep004/audit_frames")
OUT.mkdir(parents=True, exist_ok=True)

targets = [
    ("Shot A.mp4", 10),
    ("Shot B.mp4", 10),
    ("Shot C.mp4", 10),
    ("Shot D.mp4", 10),
    ("Shot E.mp4", 10),
    ("Scene 1.mp4", 5),
    ("Scene 3.mp4", 10),
    ("Scene 5.mp4", 5),
    ("Scene 7.mp4", 5),
    ("Scene 9.mp4", 10),
    ("scene 4.mp4", 5),
    ("Scene 8.mp4", 5),
    ("insert_bandage_closeup.mp4", 4)
]

for clip, count in targets:
    src = CLIPS / clip
    prefix = src.stem.replace(" ", "_")
    # extract 1 frame per 2 seconds
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-i", str(src),
        "-vf", f"fps=1/2,scale=480:270",
        str(OUT / f"{prefix}_%02d.jpg")
    ]
    subprocess.run(cmd)

print("Frames extracted. Analyzing...")
