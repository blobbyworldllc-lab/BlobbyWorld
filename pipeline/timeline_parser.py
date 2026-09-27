"""
Stage 2 — The Timeline & Prompt Parser (local, zero API tokens)

Reads the master script and breaks it into timestamped animation beats,
formatting each beat as a comma-separated Kling visual prompt built from
the character bible's canonical visual descriptors (so every generation
renders the characters identically).

Usage:
  python pipeline/timeline_parser.py --episode ep001
"""

import argparse
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
BIBLE = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))


def character_descriptor(name: str, compact: bool = False) -> str:
    """Canonical 'Name (visual)' fragment for prompt consistency.
    Crowded scenes use the short descriptor to stay under the QA gate's
    complexity limit without losing the consistency anchors."""
    key = re.sub(r"[^a-z]", "", name.lower())
    char = BIBLE["characters"].get(key)
    if not char:
        return name
    visual = char.get("visual_short", char["visual"]) if compact else char["visual"]
    return f"{char['name']} ({visual})"


def scene_to_prompt(scene: dict) -> str:
    compact = len(scene["characters"]) >= 2
    parts = [character_descriptor(c, compact) for c in scene["characters"]]
    parts.append(scene["action"].rstrip("."))
    parts.append(f"setting: {scene['setting'].rstrip('.')}")
    parts.append(f"camera: {scene['camera'].rstrip('.')}")
    parts.append(f"mood: {scene['mood'].rstrip('.')}")
    # CONSISTENCY RULE: every clip must END with the full trio in frame so
    # its last frame can seed the next generation (image-to-video chaining).
    # Kling loses character identity between independent generations.
    parts.append(CONFIG["prompt_rules"]["ending_anchor"])
    parts.append(CONFIG["prompt_rules"]["style_suffix"])
    return ", ".join(parts)


def parse_episode(episode_id: str) -> Path:
    ep_dir = BASE / "episodes" / episode_id
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))

    beats = []
    for scene in script["scenes"]:
        # Scenes backed by an existing asset (channel intro) or reusing an
        # earlier beat's clip (chorus repeats) never hit Kling - zero cost.
        if scene.get("asset"):
            status, prompt = "asset", None
        elif scene.get("reuse_of"):
            status, prompt = "reuse", None
        else:
            status, prompt = "parsed", scene_to_prompt(scene)
        beats.append({
            "episode_id": episode_id,
            "beat_id": f"{episode_id}_beat_{scene['id']:02d}",
            "start": scene["start"],
            "end": scene["end"],
            "characters": scene["characters"],
            "kling_prompt": prompt,
            "asset": scene.get("asset"),
            "reuse_of": scene.get("reuse_of"),
            "aspect_ratio": CONFIG["kling"]["aspect_ratio"],
            "motion": CONFIG["kling"]["motion"],
            "clip_seconds": CONFIG["kling"]["clip_seconds"],
            "dialogue": scene["dialogue"],
            "status": status,
            "attempts": 0,
        })

    out = ep_dir / "beats.json"
    out.write_text(json.dumps(beats, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    out = parse_episode(args.episode)
    beats = json.loads(out.read_text(encoding="utf-8-sig"))
    print(f"Parsed {len(beats)} beats -> {out}")
    for b in beats:
        desc = b["kling_prompt"][:80] + "..." if b["kling_prompt"] else f"[{b['status']}] {b.get('asset') or b.get('reuse_of')}"
        print(f"  [{b['start']}-{b['end']}] {b['beat_id']}: {desc}")


if __name__ == "__main__":
    main()
