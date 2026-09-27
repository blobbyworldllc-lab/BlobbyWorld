"""
Stage 6 — SEO and Publishing (local, zero API tokens)

Builds the transcript from the master script, then generates the optimized
YouTube title, tags, and description, formatted into upload_package.json
ready for the final (manual) upload.

Usage:
  python pipeline/seo_publisher.py --episode ep001
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
BIBLE = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))

STOPWORDS = set("""a an and are as at be but by for from has he her his i in is it its
let lets me my of on or our she so that the their them they this to up us we what when
with you your will was were oh""".split())


def build_transcript(script: dict) -> str:
    lines = []
    for scene in script["scenes"]:
        for d in scene["dialogue"]:
            lines.append(f"{d['speaker']}: {d['line']}")
    lines.append(f"[Song: {script['song']['title']}]")
    lines.extend(script["song"]["lyrics"])
    return "\n".join(lines)


def top_keywords(transcript: str, n: int = 10) -> list[str]:
    words = re.findall(r"[a-z']{3,}", transcript.lower())
    counts = Counter(w for w in words if w not in STOPWORDS)
    return [w for w, _ in counts.most_common(n)]


def build_package(script: dict) -> dict:
    hooks = script["educational_hooks"]
    characters = [c["name"] for c in BIBLE["characters"].values()]
    transcript = build_transcript(script)
    keywords = top_keywords(transcript)

    # Title: episode title + learning promise + 4K flag (thumbnail carries the face)
    title = (f"{script['title']} | Learn {hooks['math_concept'].title()} & Spelling "
             f"for Kids | Blobby World (4K)")

    tags = list(dict.fromkeys(  # dedupe, keep order
        [c.lower() for c in characters]
        + ["blobby world", "kids learning video", "educational video for kids",
           f"grade {CONFIG['education']['grade_level']} spelling",
           hooks["math_concept"], "kids songs", "4k kids animation",
           "toddler learning", "preschool learning"]
        + [f"learn to spell {w}" for w in hooks["spelling_words"]]
        + keywords[:5]
    ))

    timestamps = "\n".join(
        f"{s['start']} {s['action'][:60]}" for s in script["scenes"])

    description = f"""{script['logline']}

In this episode, kids learn {hooks['math_concept']} and practice spelling: {', '.join(w.upper() for w in hooks['spelling_words'])}!
Featuring an original song: "{script['song']['title']}"

CHAPTERS
{timestamps}

Blobby World is a 100% original animated learning series for kids aged 3-7.
New adventures with {', '.join(characters)} every week - subscribe so you never miss one!

#BlobbyWorld #KidsLearning #EducationalVideos
"""

    return {
        "episode_id": script["episode_id"],
        "made_for_kids": True,
        "ai_disclosure": True,
        "human_review_required": "Do NOT upload until a human has watched the full video and checked pipeline/standards_check_latest.json",
        "title": title[:100],
        "tags": tags[:30],
        "description": description,
        "transcript": transcript,
        "thumbnail_note": "Use expressive close-up face of Blobby (current standard: expressive face = +30% CTR)",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()

    ep_dir = BASE / "episodes" / args.episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    package = build_package(script)
    out = ep_dir / "upload_package.json"
    out.write_text(json.dumps(package, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Upload package saved: {out}")
    print(f"  Title: {package['title']}")
    print(f"  Tags : {len(package['tags'])}")


if __name__ == "__main__":
    main()
