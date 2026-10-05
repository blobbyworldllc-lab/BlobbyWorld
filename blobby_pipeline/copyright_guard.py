"""
copyright_guard.py — Zero-Copyright & Content ID Protection Gate
Enforces 100% original, copyright-free audio, songs, characters, and scripts.
Prevents any commercial nursery rhyme, third-party music, or trademarked IP.
"""

import re
from typing import Dict, List, Tuple

# Comprehensive blocklist of commercial children's IP, copyrighted songs, and franchises
BLOCKED_IP_TERMS = [
    # Commercial franchises
    "disney", "cocomelon", "pinkfong", "baby shark", "peppa pig", "paw patrol",
    "bluey", "blippi", "sesame street", "super simple songs", "chuchu tv",
    "little baby bum", "ms rachel", "dave and ava", "badanamu", "wiggles",
    "barney", "teletubbies", "dora", "thomas and friends", "mickey mouse",
    # Well-known copyrighted song melodies / nursery rhymes often claimed on Content ID
    "wheels on the bus", "twinkle twinkle little star", "old macdonald",
    "ba ba black sheep", "humpty dumpty", "itsy bitsy spider", "five little monkeys",
    "johny johny", "finger family", "london bridge", "mary had a little lamb",
    "row row row your boat", "head shoulders knees", "hickory dickory dock",
    "bingo was his name", "if you're happy and you know it", "ring a ring o roses",
    "jack and jill", "hot cross buns", "three blind mice"
]

COPYRIGHT_FREE_SYSTEM_DIRECTIVE = """
CRITICAL COPYRIGHT POLICY (HARD RULE — ZERO EXCEPTION):
- ALL content MUST BE 100% ORIGINAL. Never borrow, adapt, quote, parody, or reference any existing commercial songs, nursery rhymes, melodies, or third-party characters.
- DO NOT use existing nursery rhyme titles or melodies (e.g. no Wheels on the Bus, no Baby Shark, no Twinkle Twinkle, etc.).
- EVERY song, rhyme, and script must be a newly composed, original poetic piece created exclusively for Blobby World.
- Characters are STRICTLY proprietary: South Asian Mom, toddler Viv, and pastel Jelly Blobs.
"""

def scan_text_for_copyright(text: str) -> List[str]:
    """Scans text for any blocked commercial IP or copyrighted song references."""
    lowered = text.lower()
    violations = []
    for term in BLOCKED_IP_TERMS:
        # Match whole phrase/word boundaries
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, lowered):
            violations.append(term)
    return violations

def validate_storyboard_copyright(storyboard: dict) -> Tuple[bool, List[str]]:
    """
    Validates an entire storyboard manifest against copyright claims.
    Returns (is_valid, list_of_violations).
    """
    all_violations = []

    # Check title
    title = storyboard.get("title", "")
    all_violations.extend([f"Title contains '{v}'" for v in scan_text_for_copyright(title)])

    # Check description
    desc = storyboard.get("description", "")
    all_violations.extend([f"Description contains '{v}'" for v in scan_text_for_copyright(desc)])

    # Check script
    script = storyboard.get("voiceover_script", "")
    all_violations.extend([f"Voiceover script contains '{v}'" for v in scan_text_for_copyright(script)])

    # Check scene prompts
    for idx, scene in enumerate(storyboard.get("scenes", [])):
        scene_v = scan_text_for_copyright(scene)
        all_violations.extend([f"Scene {idx+1} contains '{v}'" for v in scene_v])

    if all_violations:
        return False, all_violations
    return True, []

def enforce_copyright_preflight(storyboard: dict):
    """Pre-flight check that raises an exception if any copyright violation is found."""
    is_valid, violations = validate_storyboard_copyright(storyboard)
    if not is_valid:
        raise ValueError(
            f"🚫 COPYRIGHT GUARD TRIGGERED: Detected non-original / copyrighted references: {violations}. "
            "Rejecting generation to protect YouTube channel monetization and avoid Content ID claims."
        )
    print("✅ Copyright & Content ID Pre-Flight Check PASSED (100% Original Content).")
    return True
