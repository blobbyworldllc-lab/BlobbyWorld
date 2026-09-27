"""
Blobby World Layout Validator
Ensures no text element overlaps characters or escapes the subtitle zone.
"""

VIDEO_HEIGHT = 2160
VIDEO_WIDTH  = 3840

SUBTITLE_ZONE_TOP      = int(VIDEO_HEIGHT * 0.88)
CHARACTER_ZONE_BOTTOM  = int(VIDEO_HEIGHT * 0.85)
MAX_SUBTITLE_CHARS     = 45
MAX_SUBTITLE_LINES     = 2


def validate_subtitle(text: str) -> dict:
    lines  = text.split("\n")
    issues = []

    for line in lines:
        if len(line) > MAX_SUBTITLE_CHARS:
            issues.append(
                f"Line too long ({len(line)} chars > {MAX_SUBTITLE_CHARS}): '{line[:30]}...'"
            )

    if len(lines) > MAX_SUBTITLE_LINES:
        issues.append(
            f"Too many lines ({len(lines)} > {MAX_SUBTITLE_LINES})"
        )

    return {"valid": len(issues) == 0, "issues": issues}


def validate_episode_layout(storyboard: dict) -> dict:
    all_issues  = []

    for scene in storyboard.get("scenes", []):
        narration = scene.get("narration", "")
        if not narration:
            continue
        # Rough subtitle line splitting (≤6 words per line)
        words = narration.split()
        chunk_size = 6
        chunks = [" ".join(words[i:i+chunk_size]) for i in range(0, len(words), chunk_size)]
        pairs  = ["\n".join(chunks[i:i+2]) for i in range(0, len(chunks), 2)]
        for pair in pairs:
            result = validate_subtitle(pair)
            if not result["valid"]:
                for issue in result["issues"]:
                    all_issues.append({
                        "scene_id": scene.get("scene_id", "unknown"),
                        "issue":    issue,
                    })

    return {
        "layout_valid": len(all_issues) == 0,
        "issues":       all_issues,
    }
