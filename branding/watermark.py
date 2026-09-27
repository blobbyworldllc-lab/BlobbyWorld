"""
Blobby World Watermark
Adds the signature PNG as a semi-transparent watermark
in the bottom-right corner throughout the entire video.
"""

from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
from PIL import Image
import numpy as np
from config import WATERMARK_WIDTH, WATERMARK_OPACITY, WATERMARK_MARGIN, VIDEO_WIDTH, VIDEO_HEIGHT


def _prepare_watermark(signature_path: str) -> np.ndarray:
    img = Image.open(signature_path).convert("RGBA")

    # Resize keeping aspect ratio
    aspect = img.height / img.width
    new_w  = WATERMARK_WIDTH
    new_h  = int(new_w * aspect)
    img    = img.resize((new_w, new_h), Image.LANCZOS)

    # Apply opacity
    r, g, b, a = img.split()
    a = a.point(lambda p: int(p * WATERMARK_OPACITY))
    img.putalpha(a)

    return np.array(img)


def add_watermark(video_clip, signature_path: str):
    """
    Composites the Blobby World signature as a watermark on the video.
    Returns a CompositeVideoClip ready for final export.
    """
    wm_array = _prepare_watermark(signature_path)
    h, w     = wm_array.shape[:2]

    x_pos = VIDEO_WIDTH  - w - WATERMARK_MARGIN
    y_pos = VIDEO_HEIGHT - h - WATERMARK_MARGIN

    wm_clip = (
        ImageClip(wm_array, ismask=False)
        .set_duration(video_clip.duration)
        .set_position((x_pos, y_pos))
    )

    return CompositeVideoClip([video_clip, wm_clip],
                               size=(VIDEO_WIDTH, VIDEO_HEIGHT))
