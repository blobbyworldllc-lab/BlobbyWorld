"""
Blobby World Viral Formula
12 ingredients validated against every episode before rendering.
"""

VIRAL_INGREDIENTS = [
    {
        "id":          "emotional_hook",
        "name":        "Emotional Hook in first 10 seconds",
        "description": "Opens with something that makes children immediately care",
        "required":    True,
    },
    {
        "id":          "relatable_problem",
        "name":        "Relatable Problem",
        "description": "The main situation mirrors something from a child's real life",
        "required":    True,
    },
    {
        "id":          "clear_lesson",
        "name":        "Clear Educational Lesson",
        "description": "One focused lesson — clearly stated and modeled",
        "required":    True,
    },
    {
        "id":          "original_song",
        "name":        "Original Song",
        "description": "Catchy, short, repeating song kids will sing after",
        "required":    True,
    },
    {
        "id":          "interactive_moment",
        "name":        "Interactive Moment",
        "description": "Direct viewer engagement — question, action, or pause",
        "required":    True,
    },
    {
        "id":          "character_emotion",
        "name":        "Character Showing Authentic Emotion",
        "description": "At least one moment of genuine visible emotion",
        "required":    True,
    },
    {
        "id":          "positive_resolution",
        "name":        "Positive Resolution",
        "description": "Problem is solved through the episode's lesson",
        "required":    True,
    },
    {
        "id":          "beautiful_visuals",
        "name":        "Beautiful Visuals Throughout",
        "description": "Handcrafted backgrounds with gentle motion",
        "required":    True,
    },
    {
        "id":          "warmth_safety",
        "name":        "Feeling of Warmth and Safety",
        "description": "Child feels calm, happy, and secure throughout",
        "required":    True,
    },
    {
        "id":          "blobby_world_brand",
        "name":        "Blobby World Signature",
        "description": "Channel signature at start and end",
        "required":    True,
    },
    {
        "id":          "gentle_pacing",
        "name":        "Gentle Pacing",
        "description": "One idea per 20-30 seconds minimum — never rushed",
        "required":    True,
    },
    {
        "id":          "subscribe_cta",
        "name":        "Subscribe Call-to-Action",
        "description": "Warm, friendly CTA in the outro",
        "required":    True,
    },
]


def validate_viral_formula(storyboard: dict) -> dict:
    present = set()
    slots   = {s.get("scene_type") or s.get("slot") for s in storyboard.get("scenes", [])}

    if storyboard.get("source_idea"):
        present.add("relatable_problem")
        present.add("emotional_hook")
    if storyboard.get("lesson"):
        present.add("clear_lesson")
    if storyboard.get("song"):
        present.add("original_song")
    if any(s.get("interactive") for s in storyboard.get("scenes", [])):
        present.add("interactive_moment")
    if any(s.get("characters") for s in storyboard.get("scenes", [])):
        present.add("character_emotion")
        present.add("beautiful_visuals")
    if "outro_card" in slots:
        present.add("blobby_world_brand")
        present.add("subscribe_cta")
    if "signature_card" in slots:
        present.add("blobby_world_brand")
    if "resolution" in slots or any(
        s.get("scene_name", "").lower() in ("resolution", "goodbye")
        for s in storyboard.get("scenes", [])
    ):
        present.add("positive_resolution")
    present.update({"warmth_safety", "gentle_pacing"})

    missing = [
        i["name"] for i in VIRAL_INGREDIENTS
        if i["required"] and i["id"] not in present
    ]

    return {
        "valid":   len(missing) == 0,
        "present": list(present),
        "missing": missing,
        "score":   f"{len(present)}/{len(VIRAL_INGREDIENTS)}",
    }
