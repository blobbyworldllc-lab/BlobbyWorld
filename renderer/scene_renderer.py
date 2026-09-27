"""
Blobby World Scene Renderer
Renders individual storyboard scenes at 4K using Manim templates.
Each scene is a self-contained class; no Claude API calls needed.
"""

import subprocess
import sys
import os
import tempfile
from pathlib import Path
from config import VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS, ASSETS_DIR


# Map from scene background string → Manim scene class
SCENE_MAP = {
    "meadow":         ("scenes.meadow",         "MeadowScene"),
    "forest":         ("scenes.forest",          "ForestScene"),
    "ocean_beach":    ("scenes.ocean_beach",     "OceanBeachScene"),
    "house_interior": ("scenes.house_interior",  "HouseInteriorScene"),
    "classroom":      ("scenes.classroom",       "ClassroomScene"),
    "playground":     ("scenes.playground",      "PlaygroundScene"),
    "rainy_day":      ("scenes.rainy_day",        "RainyDayScene"),
    "night_sky":      ("scenes.night_sky",        "NightSkyScene"),
    "garden":         ("scenes.garden",           "GardenScene"),
}


def render_scene(scene_data: dict, audio_path: str, output_path: str) -> str:
    """
    Renders a single story scene at 4K via a Manim subprocess.
    The rendered silent video is then combined with audio via FFmpeg.
    """
    background  = scene_data.get("background", "meadow")
    duration    = scene_data.get("duration_seconds", 30)
    scene_id    = scene_data.get("scene_id", "scene_000")

    if background not in SCENE_MAP:
        print(f"   WARNING: No template for '{background}', using meadow")
        background = "meadow"

    module_path, class_name = SCENE_MAP[background]

    # Write a small driver script that Manim can execute
    driver_code = _build_driver_script(module_path, class_name, scene_data, duration)
    driver_path = str(ASSETS_DIR / "temp" / f"{scene_id}_driver.py")
    with open(driver_path, "w", encoding="utf-8") as f:
        f.write(driver_code)

    # Manim renders silent video to a temp path
    silent_path = str(ASSETS_DIR / "temp" / f"{scene_id}_silent.mp4")

    cmd = [
        sys.executable, "-m", "manim",
        driver_path,
        class_name,
        "--quality", "k",          # 4K
        "--fps", str(VIDEO_FPS),
        "--output_file", silent_path,
        "--disable_caching",
        "-v", "WARNING",
    ]

    result = subprocess.run(
        cmd, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        print(f"   ERROR: Manim render failed for {scene_id}:")
        stderr = result.stderr or ""
        print(stderr[-800:])
        # Fall back to a blank-frame video with audio
        _make_fallback_video(duration, audio_path, output_path)
        return output_path

    # Mux silent video + narration audio via FFmpeg
    _mux_audio(silent_path, audio_path, output_path, duration)

    # Cleanup driver
    if os.path.exists(driver_path):
        os.remove(driver_path)

    print(f"   Rendered {scene_id} ({background}, {duration}s)")
    return output_path


def _build_driver_script(module_path: str, class_name: str,
                          scene_data: dict, duration: float) -> str:
    """Generates the temporary Python script that Manim runs."""
    import json
    scene_json = json.dumps(scene_data).replace('"', '\\"')
    return f"""
import sys, json
sys.path.insert(0, r"{Path(__file__).parent.parent}")
from {module_path} import {class_name}

class {class_name}Runner({class_name}):
    def __init__(self, **kwargs):
        scene_data    = json.loads(r'''{json.dumps(scene_data)}''')
        audio_duration = {duration}
        super().__init__(scene_data=scene_data, audio_duration=audio_duration, **kwargs)
"""


def _mux_audio(video_path: str, audio_path: str,
               output_path: str, max_duration: float):
    """Combines silent video + audio track using FFmpeg."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i",    video_path,
        "-i",    audio_path,
        "-t",    str(max_duration),
        "-map",  "0:v:0",
        "-map",  "1:a:0",
        "-c:v",  "copy",
        "-c:a",  "aac",
        "-b:a",  "320k",
        "-shortest",
        output_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        stderr = r.stderr or ""
        print(f"   WARNING: FFmpeg mux failed: {stderr[-400:]}")


def _make_fallback_video(duration: float, audio_path: str, output_path: str):
    """Generates a simple warm-color placeholder when Manim fails."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"color=c=0xFFF8F0:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:r={VIDEO_FPS}:d={duration}",
        "-i", audio_path,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-crf", "23",
        "-c:a", "aac", "-b:a", "320k",
        "-shortest",
        output_path,
    ]
    subprocess.run(cmd, capture_output=True)
