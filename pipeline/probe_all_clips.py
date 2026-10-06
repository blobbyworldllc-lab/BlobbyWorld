import subprocess
from pathlib import Path

CLIPS = Path("pipeline/episodes/ep004/reference_assets/video_clips")

def probe_clip(name):
    p = CLIPS / name
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip())
    print(f"{name:30s} -> duration: {dur:.2f}s")

for f in sorted(CLIPS.glob("*.mp4")):
    probe_clip(f.name)
