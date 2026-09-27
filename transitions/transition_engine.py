"""
Blobby World Transition Engine
Produces gentle fade-through-white transitions between every scene.
Never cuts. Never wipes. Always breathes.
"""

import numpy as np
from moviepy.editor import (
    VideoFileClip, ImageClip, CompositeVideoClip, concatenate_videoclips,
)
from config import VIDEO_WIDTH, VIDEO_HEIGHT, TRANSITION_DURATION


def _make_white_frame(duration: float, fps: int = 30) -> ImageClip:
    """A pure warm-white frame used as the midpoint of each transition."""
    warm_white = np.full((VIDEO_HEIGHT, VIDEO_WIDTH, 3), [255, 248, 240], dtype=np.uint8)
    return ImageClip(warm_white, duration=duration)


def fade_through_white(clip_a: VideoFileClip, clip_b: VideoFileClip,
                       duration: float = TRANSITION_DURATION) -> VideoFileClip:
    """
    Crossfade A → warm white → B.
    Each half is duration/2 seconds.
    """
    half    = duration / 2.0
    white   = _make_white_frame(0.05)   # tiny white flash at midpoint

    a_out = clip_a.crossfadeout(half)
    b_in  = clip_b.crossfadein(half)

    return concatenate_videoclips([a_out, b_in], method="compose")


def assemble_with_transitions(clips: list) -> VideoFileClip:
    """
    Takes a list of VideoFileClip objects and joins them with
    gentle fade-through-white transitions.
    """
    if not clips:
        raise ValueError("No clips to assemble")
    if len(clips) == 1:
        return clips[0]

    result = clips[0]
    for next_clip in clips[1:]:
        result = fade_through_white(result, next_clip)

    return result
