"""
Stage 2 — Shot planner: master script -> one Muse prompt per shot (local, no API)

Each shot prompt is built so the episode plays as ONE continuous film, not a
pile of separate AI clips:

  1. PRESERVATION LOCK   keep every character exactly as in the references
                         (docs/MUSE_PROMPT_ENGINEERING_GUIDE.md part 1)
  2. CONTINUE FROM       starts exactly where the previous shot ended
                         (its end_state), same place, same lighting
                         - or an explicit TRANSITION when the script has one
  3. ACTION              one clear action + camera, no cuts
  4. CHARACTER LOCKS     identical canon wording every shot (canon.py)
  5. SIZE LOCK           relative heights when 2+ characters share the frame
  6. HEADCOUNT           exactly one of each character, nobody pops in/out
  7. END ON              the end_state, held still for the last second so its
                         last frame can seed the next shot
  8. JOY + STYLE         happy faces, dream-world style

Every beat also lists the reference images to attach in Muse: the
character sheet, the title image, and the previous shot's last frame.

The story gate (story_lint.py) must pass first; this stage refuses to build
prompts for a script that fails it.

Usage:
  python pipeline/timeline_parser.py --episode ep007
"""

import argparse
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
from story_lint import lint, _seconds  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))

JOY_LOCK = ("Faces stay happy and expressive the whole shot: wide smiles, sparkling eyes, "
            "giggles (at bedtime: cozy, sleepy-happy smiles); never bored, angry, scared or blank")


class StoryGateFailed(Exception):
    """The script failed story_lint; no prompts are built."""


SPELLED = re.compile(r"\b[A-Za-z](?:\s?-\s?[A-Za-z]){2,}\b")


def despell(line: str) -> str:
    """'B-R-U-S-H, brush!' becomes 'brush, brush!'. The video engine never needs the spelling (the song is
    added later) and spelled letters invite it to draw text on screen."""
    return re.sub(r" {2,}", " ", SPELLED.sub(lambda m: re.sub(r"[\s-]", "", m.group(0)).lower(), line))


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def character_descriptor(name: str, compact: bool = True) -> str:
    """Canonical lock text for one character (kept for older callers)."""
    return canon.lock_text(name, compact=compact)


def scene_to_prompt(scene: dict, prev: dict | None) -> str:
    names = canon.by_height(scene["characters"])

    describe = CONFIG["muse"].get("describe_characters", False)
    if describe:
        keep = "in the attached character sheet and the previous video"
    else:
        # Muse has every character saved (screenshots + intermuse_context):
        # name them, don't re-describe them.
        keep = (f"in your saved character references ({CONFIG['muse'].get('context_file', 'intermuse_context')}) "
                "and the previous video")
    lines = [
        f"Keep {_join(names)} exactly the same from all angles, 100% unchanged as {keep}. "
        "Then generate this:",
    ]
    if scene.get("transition"):
        lines.append(f"TRANSITION: {scene['transition'].rstrip('.')}. "
                     f"New place: {scene['location'].rstrip('.')}.")
    elif prev is not None:
        lines.append(f"CONTINUE FROM THE PREVIOUS SHOT: it starts exactly where the last shot "
                     f"ended ({prev['end_state'].rstrip('.')}), same place "
                     f"({scene['location'].rstrip('.')}), same lighting, same positions.")
    else:
        lines.append(f"OPENING SHOT in {scene['location'].rstrip('.')}.")

    camera = f" Camera: {scene['camera'].rstrip('.')}." if scene.get("camera") else ""
    lines.append(f"ACTION (one continuous shot, no cuts): {scene['action'].rstrip('.')}.{camera}")
    sung = [despell(l.strip()) for l in scene.get("lyrics") or [] if l.strip()]
    if sung:
        lines.append("SONG: this shot is set to the episode song; the characters act out "
                     "these sung words with big, bouncy moves on the beat: "
                     + " / ".join(f"'{l}'" for l in sung) + ". No lip-sync: the song is added in the edit.")

    if describe:
        lines.append("CHARACTERS: " + " | ".join(canon.lock_text(n, compact=True) for n in names))
        size = canon.height_line(names)
        if size:
            lines.append(size)

    enters = [canon.canonical_name(n) for n in scene.get("enters") or []]
    exits = [canon.canonical_name(n) for n in scene.get("exits") or []]
    headcount = f"HEADCOUNT: exactly one of each: {', '.join(names)}. No clones, no extra characters."
    stay = [n for n in names if n not in enters and n not in exits]
    if stay:
        headcount += f" {_join(stay)} {'stays' if len(stay) == 1 else 'stay'} clearly in frame the whole shot."
    if enters:
        headcount += f" {_join(enters)} {'walks' if len(enters) == 1 else 'walk'} in during the shot (show the entrance)."
    if exits:
        headcount += f" {_join(exits)} {'walks' if len(exits) == 1 else 'walk'} out during the shot (show the exit)."
    lines.append(headcount)

    end = re.sub(r"[;,]?\s*(and )?hold(ing)? (this )?(it )?still\b[^;.]*$", "", scene["end_state"].rstrip(". "),
                 flags=re.I).rstrip(" ;,.")
    lines.append(f"END ON: {end}; hold this still for the last second.")
    if scene.get("mood"):
        lines.append(f"Mood: {scene['mood'].rstrip('.')}.")
    lines.append(JOY_LOCK + ".")
    if (CONFIG.get("assembly") or {}).get("dialogue_voices", True):
        lines.append("AUDIO: sound effects and ambience only; no speech, no singing "
                     "(voices and music are added later).")
    lines.append(CONFIG["prompt_rules"]["style_suffix"] + ".")
    return "\n".join(lines)


def build_beats(episode_id: str, script: dict) -> list[dict]:
    result = lint(script, CONFIG.get("muse"))
    if result["errors"]:
        raise StoryGateFailed(
            f"Story gate FAILED for {episode_id} ({len(result['errors'])} errors); "
            "fix the script first:\n  - " + "\n  - ".join(result["errors"]))

    muse = CONFIG["muse"]
    refs = [str(p.relative_to(canon.ROOT)) for p in canon.reference_images()]
    required = canon.required_reference()

    beats = []
    prev_scene, prev_beat = None, None
    for scene in script["scenes"]:
        beat_id = f"{episode_id}_beat_{int(scene['id']):02d}"
        chain = None if (prev_beat is None or scene.get("transition")) else prev_beat
        attach = list(refs)
        if chain:
            attach.append(f"LAST FRAME OF {chain}")
        prompt = scene_to_prompt(scene, prev_scene)
        beats.append({
            "episode_id": episode_id,
            "beat_id": beat_id,
            "provider": "muse",
            "start": scene["start"],
            "end": scene["end"],
            "clip_seconds": round(_seconds(scene["end"]) - _seconds(scene["start"]), 2),
            "purpose": scene["purpose"],
            "location": scene["location"],
            "camera": scene.get("camera", ""),
            "characters": [canon.canonical_name(n) for n in scene["characters"]],
            "action": scene["action"],
            "end_state": scene["end_state"],
            "enters": [canon.canonical_name(n) for n in scene.get("enters") or []],
            "exits": [canon.canonical_name(n) for n in scene.get("exits") or []],
            "chain_from": chain,
            "reference_images": attach,
            "requires_reference": str(required.relative_to(canon.ROOT)) if required else None,
            "prompt": prompt,
            "kling_prompt": prompt,  # legacy key still read by token_qa_gate/qa_vision
            "aspect_ratio": muse["aspect_ratio"],
            "takes": muse.get("takes_per_beat", 1),
            "dialogue": scene.get("dialogue", []),
            "lyrics": scene.get("lyrics", []),
            "status": "parsed",
            "attempts": 0,
        })
        prev_scene, prev_beat = scene, beat_id
    return beats


def parse_episode(episode_id: str) -> Path:
    ep_dir = BASE / "episodes" / episode_id
    import outline
    from story_review import require_passed
    approved = outline.require_passed(ep_dir)  # the story was planned and approved first
    require_passed(ep_dir)  # only a script the story editor passed becomes Muse prompts
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    drift = outline.follows(script, approved)
    if drift:
        raise StoryGateFailed("screenplay doesn't follow the approved outline:\n  - " + "\n  - ".join(drift))
    beats = build_beats(episode_id, script)
    out = ep_dir / "beats.json"
    out.write_text(json.dumps(beats, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    try:
        out = parse_episode(args.episode)
    except StoryGateFailed as e:
        print(e)
        sys.exit(1)
    beats = json.loads(out.read_text(encoding="utf-8-sig"))
    print(f"Planned {len(beats)} shots -> {out}")
    for b in beats:
        chain = f"  <- last frame of {b['chain_from']}" if b["chain_from"] else ""
        print(f"  [{b['start']}-{b['end']}] {b['beat_id']} ({b['purpose']}){chain}")


if __name__ == "__main__":
    main()
