"""
viral_engine.py — 1M+ Views Retention & Growth Optimization Engine
Enforces YouTube algorithm optimization, high retention pacing, SEO tags,
and thumbnail generation for maximum organic reach.
"""

import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent

# YouTube 1M+ Views Metadata Optimization
VIRAL_TAGS = [
    "#BlobbyWorld", "#KidsSongs", "#Cartoon", "#ToddlerStories",
    "#BedtimeStories", "#3DAnimation", "#PixarStyle", "#CocomelonStyle",
    "#EducationalCartoons", "#NurseryRhymes", "#BabyCartoons"
]

SEO_KEYWORDS = [
    "Blobby World cartoon", "bedtime story for toddlers", "cute 3D animation for kids",
    "mom and toddler bedtime", "calming bedtime cartoons", "goodnight song for kids"
]

def optimize_metadata(title: str, description: str) -> dict:
    """Enriches video titles and descriptions with viral YouTube SEO tags and retention triggers."""
    optimized_title = title if "Blobby World" in title else f"{title} | Blobby World"
    # Ensure title is under 70 chars for optimal mobile display CTR
    if len(optimized_title) > 75:
        optimized_title = optimized_title[:72] + "..."

    seo_block = (
        f"\n\n✨ Welcome to Blobby World Official! ✨\n"
        f"Join loving Mom and curious Viv in their magical bedtime adventure!\n\n"
        f"🌟 SUBSCRIBE for new episodes every week: @BlobbyWorld\n"
        f"❤️ Made for Kids & Families | Safe, Gentle & Calming\n\n"
        f"{' '.join(VIRAL_TAGS)}"
    )

    full_description = f"{description.strip()}{seo_block}"

    return {
        "title": optimized_title,
        "description": full_description,
        "tags": [t.replace("#", "") for t in VIRAL_TAGS] + SEO_KEYWORDS
    }

def generate_viral_thumbnail(scene_image_path: str, title_text: str, output_path: str):
    """
    Generates a high-CTR YouTube thumbnail (1280x720 / 1920x1080)
    with high contrast, warm vignette, and clean child-friendly title typography.
    """
    with Image.open(scene_image_path) as im:
        thumb = im.resize((1920, 1080), Image.Resampling.LANCZOS).convert("RGBA")

    # High-CTR bottom gradient shadow for text readability
    draw = ImageDraw.Draw(thumb)
    for y in range(850, 1080):
        alpha = int(180 * ((y - 850) / 230))
        draw.line([(0, y), (1920, y)], fill=(10, 15, 30, alpha))

    # Bold thumbnail headline
    display_title = title_text.split("|")[0].split("!")[0].strip().upper()
    if len(display_title) > 30:
        display_title = display_title[:27] + "..."

    try:
        font = ImageFont.truetype("arialbd.ttf", 72)
    except Exception:
        try:
            font = ImageFont.truetype("arial.ttf", 72)
        except Exception:
            font = ImageFont.load_default()

    # Drop shadow
    draw.text((72, 932), display_title, fill=(0, 0, 0, 240), font=font)
    # Bright golden-yellow text for maximum YouTube CTR
    draw.text((70, 930), display_title, fill=(255, 225, 60, 255), font=font)

    thumb.convert("RGB").save(output_path, "JPEG", quality=95)
    print(f"🌟 High-CTR Viral Thumbnail generated at: {output_path}")
    return output_path
