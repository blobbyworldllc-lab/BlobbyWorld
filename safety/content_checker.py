"""
Blobby World Content Safety Checker
Blocks offensive or age-inappropriate content before any video is generated.

Uses whole-word regex matching to avoid false positives like:
  "hell" matching "hello", "shell", "shelter"
  "hit"  matching "white", "within"
  "fat"  matching "father", "fate"
"""

import re

BLOCKED_CONTENT = [
    "damn", "hell", "crap", "shut up", "idiot", "stupid", "dumb",
    "kill", "hurt", "punch", "hit", "fight", "blood", "weapon", "gun",
    "nightmare", "terrifying", "horror",
    "fat", "ugly", "loser",
    "alcohol", "drunk", "drug", "death",
]

REVIEW_NEEDED = [
    "scared", "angry", "mean", "bad", "wrong", "cry", "lost", "alone",
]

# Pre-compile whole-word patterns once at import time
_BLOCK_PATTERNS  = [(w, re.compile(r'\b' + re.escape(w) + r'\b', re.IGNORECASE))
                    for w in BLOCKED_CONTENT]
_REVIEW_PATTERNS = [(w, re.compile(r'\b' + re.escape(w) + r'\b', re.IGNORECASE))
                    for w in REVIEW_NEEDED]


def check_text(text: str) -> dict:
    blocks  = [w for w, pat in _BLOCK_PATTERNS  if pat.search(text)]
    reviews = [w for w, pat in _REVIEW_PATTERNS if pat.search(text)]
    return {
        "safe":         len(blocks) == 0,
        "blocked":      blocks,
        "needs_review": reviews,
        "word_count":   len(text.split()),
    }


def run_all_safety_checks(storyboard: dict) -> dict:
    all_issues  = []
    overall_safe = True

    # Check source idea
    idea_result = check_text(storyboard.get("source_idea", ""))
    if not idea_result["safe"]:
        overall_safe = False
        for w in idea_result["blocked"]:
            all_issues.append({
                "location":   "source_idea",
                "severity":   "block",
                "suggestion": f"Blocked word '{w}' found in source idea",
            })

    # Check every scene narration
    for scene in storyboard.get("scenes", []):
        narration = scene.get("narration", "")
        if not narration:
            continue
        result = check_text(narration)
        if not result["safe"]:
            overall_safe = False
            for w in result["blocked"]:
                all_issues.append({
                    "location":   scene.get("scene_id", "unknown"),
                    "severity":   "block",
                    "suggestion": f"Blocked word '{w}' in scene narration",
                })
        for w in result["needs_review"]:
            all_issues.append({
                "location":   scene.get("scene_id", "unknown"),
                "severity":   "review",
                "suggestion": f"Review word '{w}' in context",
            })

    # Check song lyrics
    song = storyboard.get("song", {})
    if song.get("lyrics"):
        lyric_result = check_text(song["lyrics"])
        if not lyric_result["safe"]:
            overall_safe = False
            for w in lyric_result["blocked"]:
                all_issues.append({
                    "location":   "song_lyrics",
                    "severity":   "block",
                    "suggestion": f"Blocked word '{w}' in song lyrics",
                })

    return {
        "overall_safe": overall_safe,
        "all_issues":   all_issues,
        "issue_count":  len(all_issues),
    }
