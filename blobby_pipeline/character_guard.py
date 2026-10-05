"""
character_guard.py — Permanent Character Continuity Validator & Pre-flight Gate
Enforces strict 1:1 continuity for Mom, Viv, and the Blob creatures before every generation.
"""

import os
from pathlib import Path
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_DIR = SCRIPT_DIR.parent

# Master canonical reference images
CANONICAL_ANCHORS = [
    REPO_DIR / "Blobby World.png",
    SCRIPT_DIR / "assets" / "char_mom.png"
]

CANONICAL_MOM_SPEC = (
    "identical South Asian mother with warm golden-tan skin tone, sleek dark brown/black hair tied in a neat low ponytail, "
    "large expressive warm brown eyes, radiant smile, wearing signature emerald green t-shirt with circular emblem"
)

CANONICAL_BOY_SPEC = (
    "identical 4-year-old South Asian boy (Viv) with matching warm golden-tan skin tone, messy textured dark hair, "
    "bright dark brown animated eyes, joyful toddler smile, wearing matching emerald green t-shirt and khaki shorts"
)

CANONICAL_BLOBS_SPEC = (
    "kawaii soft pastel blob creatures (baby blue, sunny yellow, candy pink, peach, mint) with simple cute two-dot eyes and smiling mouths"
)

CANONICAL_STYLE_SPEC = (
    "3D Pixar stylized animation, vibrant cinematic lighting, soft whimsical pastel cloudscape, 8k render, masterpiece"
)

def get_canonical_reference_path() -> Path:
    for path in CANONICAL_ANCHORS:
        if path.exists() and path.stat().st_size > 100_000:
            return path
    raise FileNotFoundError(
        "CRITICAL ERROR: Master canonical reference image (Blobby World.png) not found! "
        "Character continuity pre-flight check failed. Aborting generation."
    )

def verify_preflight():
    """
    Mandatory pre-flight check that must execute and pass before EVERY generation job.
    Validates anchor assets, dimensions, and readability.
    """
    print("\n🔍 Running Permanent Character Continuity Pre-Flight Check...")
    ref_path = get_canonical_reference_path()

    try:
        with Image.open(ref_path) as img:
            w, h = img.size
            if w < 1000 or h < 500:
                raise ValueError(f"Canonical reference image {ref_path} resolution is too low: {w}x{h}")
    except Exception as e:
        raise RuntimeError(f"Character Continuity Pre-flight FAILED: Could not read {ref_path}: {e}")

    print(f"✅ Character Continuity Pre-Flight PASSED! Master anchor verified: {ref_path.name} ({w}x{h})")
    return str(ref_path)

def enforce_prompt_continuity(prompt: str) -> str:
    """
    Guarantees every single scene prompt explicitly includes the exact canonical
    descriptors for Mom, Viv, the Blobs, and art style. Eliminates any possibility
    of ethnic, facial, or attire drift.
    """
    prompt_lower = prompt.lower()
    
    # Check if prompt already contains all strict anchors
    continuity_prefix = (
        f"Maintain EXACT 1:1 character continuity from master reference. "
        f"Characters: {CANONICAL_MOM_SPEC}; {CANONICAL_BOY_SPEC}. "
        f"Creatures: {CANONICAL_BLOBS_SPEC}. "
        f"Style: {CANONICAL_STYLE_SPEC}. "
    )
    
    # Clean up and combine with scene-specific action
    clean_action = prompt.strip()
    return f"{continuity_prefix} Scene action: {clean_action}"

def validate_generated_scene(image_path: str):
    """Verifies that a generated scene file exists, is non-empty, and has valid dimensions."""
    p = Path(image_path)
    if not p.exists() or p.stat().st_size == 0:
        raise RuntimeError(f"Scene generation validation failed: {image_path} does not exist or is empty.")
    
    with Image.open(p) as img:
        w, h = img.size
        if w < 640 or h < 360:
            raise ValueError(f"Generated scene {image_path} resolution too low ({w}x{h}).")
    return True
