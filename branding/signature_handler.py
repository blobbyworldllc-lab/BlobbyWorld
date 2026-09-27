"""
Blobby World Signature Handler
Renders the animated intro and outro signature cards.
Uses PIL for text rendering — no ImageMagick dependency.
"""

import numpy as np
from pathlib import Path
from moviepy.editor import (
    ImageClip, AudioFileClip, CompositeVideoClip,
    VideoFileClip, concatenate_videoclips,
)
from PIL import Image, ImageDraw, ImageFont
from config import VIDEO_WIDTH, VIDEO_HEIGHT, SIGNATURE_IMAGE


def _make_text_frame(text: str, width: int, height: int,
                     font_size: int = 80, color: tuple = (255, 255, 255),
                     stroke_color: tuple = (0, 0, 0), stroke_width: int = 4,
                     bg_alpha: int = 0) -> np.ndarray:
    """
    Renders a text string onto a transparent RGBA numpy array using PIL.
    No ImageMagick required.
    """
    img = Image.new("RGBA", (width, height), (0, 0, 0, bg_alpha))
    draw = ImageDraw.Draw(img)

    # Try to use a nice font; fall back to default
    font = None
    font_candidates = [
        "arialbd.ttf", "Arial_Bold.ttf", "DejaVuSans-Bold.ttf",
        "FreeSansBold.ttf", "LiberationSans-Bold.ttf",
    ]
    for fname in font_candidates:
        try:
            font = ImageFont.truetype(fname, font_size)
            break
        except (IOError, OSError):
            continue
    if font is None:
        font = ImageFont.load_default()

    # Measure text size
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (width  - tw) // 2
    y = (height - th) // 2

    # Draw stroke (outline)
    for dx in range(-stroke_width, stroke_width + 1):
        for dy in range(-stroke_width, stroke_width + 1):
            if dx != 0 or dy != 0:
                draw.text((x + dx, y + dy), text, font=font,
                           fill=(*stroke_color, 255))

    # Draw main text
    draw.text((x, y), text, font=font, fill=(*color, 255))

    return np.array(img)


def build_signature_clip(jingle_path: str, mode: str = "intro") -> CompositeVideoClip:
    """
    Build the signature card video clip.
    mode='intro'  -> 5 seconds, scale-in animation
    mode='outro'  -> 8 seconds, with subscribe text overlay
    """
    duration = 5.0 if mode == "intro" else 8.0

    sig_img = Image.open(str(SIGNATURE_IMAGE)).convert("RGBA")
    sig_arr = np.array(sig_img.resize((VIDEO_WIDTH, VIDEO_HEIGHT), Image.LANCZOS))

    # Base clip: signature image with fade in/out
    base = (
        ImageClip(sig_arr[:, :, :3])
        .set_duration(duration)
        .fadein(0.8)
        .fadeout(0.8)
    )

    layers = [base]

    if mode == "outro":
        # Build subscribe overlay using PIL (no ImageMagick needed)
        subscribe_text = "Thanks for watching!   Like  *  Share  *  Subscribe"
        txt_arr = _make_text_frame(
            text         = subscribe_text,
            width        = VIDEO_WIDTH,
            height       = 160,
            font_size    = 72,
            color        = (255, 255, 255),
            stroke_color = (0, 0, 0),
            stroke_width = 4,
        )
        y_pos = int(VIDEO_HEIGHT * 0.84)
        txt_clip = (
            ImageClip(txt_arr, ismask=False)
            .set_duration(duration)
            .set_position(("center", y_pos))
            .fadein(1.2)
        )
        layers.append(txt_clip)

    final = CompositeVideoClip(layers, size=(VIDEO_WIDTH, VIDEO_HEIGHT))

    # Attach jingle audio
    if Path(jingle_path).exists():
        jingle = AudioFileClip(jingle_path)
        if jingle.duration > duration:
            jingle = jingle.subclip(0, duration)
        final = final.set_audio(jingle)

    return final
