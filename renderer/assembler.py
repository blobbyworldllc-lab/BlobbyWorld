"""
Blobby World Final Video Assembler
Stitches all rendered scene clips together with transitions.
Returns a single MoviePy clip ready for 4K export.
"""

import os
from moviepy.editor import VideoFileClip, concatenate_videoclips
from transitions.transition_engine import assemble_with_transitions
from config import VIDEO_WIDTH, VIDEO_HEIGHT


def assemble_final_video(storyboard: dict) -> VideoFileClip:
    """
    Loads all rendered scene video files and assembles them with
    gentle fade-through-white transitions.
    Returns the assembled VideoFileClip (no audio — added by main.py).
    """
    clips = []

    for scene in storyboard.get("scenes", []):
        video_path = scene.get("assets", {}).get("video_path")
        if not video_path or not os.path.exists(video_path):
            print(f"   SKIP {scene.get('scene_id')}: video not found")
            continue
        try:
            clip = VideoFileClip(video_path, target_resolution=(VIDEO_HEIGHT, VIDEO_WIDTH))
            clips.append(clip)
        except Exception as e:
            print(f"   WARNING: Could not load {video_path}: {e}")

    if not clips:
        raise RuntimeError("No scene clips found to assemble!")

    print(f"   Assembling {len(clips)} scenes...")
    final = assemble_with_transitions(clips)
    print(f"   Total duration: {final.duration:.1f}s")
    return final
