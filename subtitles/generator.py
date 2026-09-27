"""
Blobby World Subtitle Generator
Auto-generates SRT files and burns word-synced subtitles
into the bottom 10-12% of the frame — never higher.

Uses PIL for subtitle rendering — no ImageMagick dependency.
"""

import math
import os
import numpy as np
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
from PIL import Image, ImageDraw, ImageFont
from config import (
    VIDEO_WIDTH, VIDEO_HEIGHT,
    SUBTITLE_FONT_SIZE, SUBTITLE_STROKE_W,
    SUBTITLE_ZONE_Y, SUBTITLE_MAX_CHARS, SUBTITLE_MAX_LINES,
)


def _chunk_timing(timing_data: list, max_words: int = 6) -> list:
    """
    Groups word-level timing into subtitle chunks of max_words words.
    Returns list of {"text": str, "start_ms": int, "end_ms": int}
    """
    chunks = []
    i      = 0
    while i < len(timing_data):
        group    = timing_data[i:i + max_words]
        text     = " ".join(w["word"] for w in group)
        start_ms = group[0]["start_ms"]
        end_ms   = group[-1]["start_ms"] + group[-1]["duration_ms"]
        chunks.append({"text": text, "start_ms": start_ms, "end_ms": end_ms})
        i += max_words
    return chunks


def _ms_to_srt_time(ms: int) -> str:
    h  = ms // 3_600_000;  ms %= 3_600_000
    m  = ms // 60_000;     ms %= 60_000
    s  = ms // 1_000;      ms %= 1_000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def generate_srt(timing_data: list, out_path: str) -> str:
    """
    Writes a properly formatted SRT file.
    Returns the path.
    """
    chunks = _chunk_timing(timing_data, max_words=6)
    lines  = []
    for idx, chunk in enumerate(chunks, start=1):
        lines.append(str(idx))
        lines.append(f"{_ms_to_srt_time(chunk['start_ms'])} --> {_ms_to_srt_time(chunk['end_ms'])}")
        lines.append(chunk["text"])
        lines.append("")

    os.makedirs(os.path.dirname(out_path) if os.path.dirname(out_path) else ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"   SRT saved: {out_path} ({len(chunks)} subtitle chunks)")
    return out_path


def _make_subtitle_frame(text: str, width: int, height: int = 160) -> np.ndarray:
    """
    Renders a subtitle string as a PIL RGBA image (numpy array).
    White text with black stroke on transparent background.
    No ImageMagick dependency.
    """
    img  = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Load best available font
    font = None
    for fname in ["arialbd.ttf", "Arial_Bold.ttf", "DejaVuSans-Bold.ttf",
                  "FreeSansBold.ttf", "LiberationSans-Bold.ttf"]:
        try:
            font = ImageFont.truetype(fname, SUBTITLE_FONT_SIZE)
            break
        except (IOError, OSError):
            continue
    if font is None:
        font = ImageFont.load_default()

    # Center the text
    bbox = draw.textbbox((0, 0), text, font=font)
    tw   = bbox[2] - bbox[0]
    th   = bbox[3] - bbox[1]
    x    = (width  - tw) // 2
    y    = (height - th) // 2

    # Stroke (outline)
    sw = SUBTITLE_STROKE_W
    for dx in range(-sw, sw + 1):
        for dy in range(-sw, sw + 1):
            if dx != 0 or dy != 0:
                draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0, 255))

    # Main text
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))

    return np.array(img)


def burn_subtitles(video_clip, timing_data: list):
    """
    Burns word-synced subtitles onto the video clip.
    Text is white with black stroke, bottom 10-12% zone ONLY.
    Returns a CompositeVideoClip.
    Uses PIL — no ImageMagick required.
    """
    chunks    = _chunk_timing(timing_data, max_words=6)
    sub_clips = []
    y_position = int(VIDEO_HEIGHT * 0.89)
    sub_height = 160  # pixel height of the subtitle band

    for chunk in chunks:
        start_s = chunk["start_ms"] / 1000.0
        end_s   = chunk["end_ms"]   / 1000.0
        dur     = max(0.1, end_s - start_s)

        try:
            frame = _make_subtitle_frame(chunk["text"], VIDEO_WIDTH - 200, sub_height)
            clip  = (
                ImageClip(frame, ismask=False)
                .set_start(start_s)
                .set_duration(dur)
                .set_position(("center", y_position))
            )
            sub_clips.append(clip)
        except Exception as e:
            print(f"   WARNING: subtitle clip failed: {e}")

    if not sub_clips:
        return video_clip

    return CompositeVideoClip(
        [video_clip] + sub_clips,
        size=(VIDEO_WIDTH, VIDEO_HEIGHT),
    )
