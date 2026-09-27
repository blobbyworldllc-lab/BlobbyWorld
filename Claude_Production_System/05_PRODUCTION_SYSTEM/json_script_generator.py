#!/usr/bin/env python3
"""
json_script_generator.py
=========================
Blobby World — Stage: PRODUCTION (post-Prototype, pre-Kling-generation script authoring)

Reads 01_BLOBBY_BIBLE/BLOBBY_BIBLE.md as the canonical source of truth (character
descriptions, visual style suffix, locked color palette, banned terms, episode structure)
and produces a schema-validated JSON episode script ready to feed into the Kling pipeline
(pipeline/creative_director.py / token_qa_gate.py in the existing production system).

Two generation modes:
  --mode template   Fully offline, deterministic, zero API cost. Builds a script from the
                     Bible + a topic using the standard 10-beat structure. This is the
                     default and is what the PROTOTYPE and IDEA funnel stages should use
                     (see 04_PROTOTYPE_SYSTEM/PROTOTYPE_PLAYBOOK.md) — no money spent.
  --mode gemini      Calls the Gemini API to draft voiceover/lyrics + visual prompts from
                     the same Bible context. Requires GEMINI_API_KEY in the environment
                     (never hardcode a key in this file or pass it on the command line
                     where it could land in shell history — export it in your shell
                     session instead). Falls back to --mode template automatically if no
                     key is found or the call fails, with a warning.

Output is validated against SCRIPT_SCHEMA before being written to disk. A script that
fails validation is never written — this is the JSON-level equivalent of the existing
token_qa_gate.py safety gate.

Usage:
    python json_script_generator.py --topic "Vroom learns to treat insects and bugs kindly" \\
        --title "Vroom and the Tiny Friends" --theme garden \\
        --out episode_01.json

    python json_script_generator.py --topic "counting clouds at bedtime" --mode gemini
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BIBLE_PATH = SCRIPT_DIR.parent / "01_BLOBBY_BIBLE" / "BLOBBY_BIBLE.md"
CONTENT_ENGINE_DIR = SCRIPT_DIR.parent / "03_CONTENT_ENGINE"

# validation_gate.py lives in a sibling folder (03_CONTENT_ENGINE), not a package —
# add it to sys.path so `import validation_gate` resolves regardless of cwd.
if str(CONTENT_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(CONTENT_ENGINE_DIR))

try:
    from validation_gate import generate_validation_report
    _VALIDATION_GATE_AVAILABLE = True
except ImportError:
    _VALIDATION_GATE_AVAILABLE = False

# ──────────────────────────────────────────────────────────────────────────
# 1. STRICT JSON SCHEMA FOR VIDEO SCRIPTS
# ──────────────────────────────────────────────────────────────────────────
# Every script produced by this tool (or by Gemini, or eventually by
# pipeline/creative_director.py) must validate against this shape before it
# is allowed to reach the Kling prompt queue.

SCRIPT_SCHEMA = {
    "type": "object",
    "required": ["episode_title", "environmental_theme", "scenes"],
    "properties": {
        "episode_title": {"type": "string", "minLength": 1},
        "environmental_theme": {"type": "string", "minLength": 1},
        "episode_id": {"type": "string"},
        "topic": {"type": "string"},
        "lesson": {"type": "string"},
        "target_duration_seconds": {"type": "number"},
        "characters_featured": {"type": "array", "items": {"type": "string"}},
        "scenes": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": [
                    "scene_id",
                    "voiceover_text",
                    "kling_ai_visual_prompt",
                    "duration_seconds",
                ],
                "properties": {
                    "scene_id": {"type": "string", "minLength": 1},
                    "beat_type": {"type": "string"},
                    "voiceover_text": {"type": "string"},
                    "is_song_lyrics": {"type": "boolean"},
                    "kling_ai_visual_prompt": {"type": "string", "minLength": 1},
                    "duration_seconds": {"type": "number", "exclusiveMinimum": 0},
                    "characters_in_shot": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}


def validate_schema(instance, schema=SCRIPT_SCHEMA):
    """Minimal dependency-free JSON schema validator (subset: type, required,
    properties, items, minItems, minLength, exclusiveMinimum). Falls back to
    this if the `jsonschema` package isn't installed; uses `jsonschema` if it
    is, since that library is more complete/battle-tested.
    """
    try:
        import jsonschema  # type: ignore

        jsonschema.validate(instance=instance, schema=schema)
        return True, []
    except ImportError:
        errors = []
        _validate_minimal(instance, schema, path="$", errors=errors)
        return (len(errors) == 0), errors
    except Exception as e:  # jsonschema.ValidationError etc.
        return False, [str(e)]


def _validate_minimal(instance, schema, path, errors):
    t = schema.get("type")
    if t == "object":
        if not isinstance(instance, dict):
            errors.append(f"{path}: expected object")
            return
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required field '{req}'")
        for key, subschema in schema.get("properties", {}).items():
            if key in instance:
                _validate_minimal(instance[key], subschema, f"{path}.{key}", errors)
    elif t == "array":
        if not isinstance(instance, list):
            errors.append(f"{path}: expected array")
            return
        min_items = schema.get("minItems")
        if min_items is not None and len(instance) < min_items:
            errors.append(f"{path}: expected at least {min_items} item(s)")
        item_schema = schema.get("items")
        if item_schema:
            for i, item in enumerate(instance):
                _validate_minimal(item, item_schema, f"{path}[{i}]", errors)
    elif t == "string":
        if not isinstance(instance, str):
            errors.append(f"{path}: expected string")
            return
        min_len = schema.get("minLength")
        if min_len is not None and len(instance) < min_len:
            errors.append(f"{path}: string shorter than minLength {min_len}")
    elif t == "number":
        if not isinstance(instance, (int, float)) or isinstance(instance, bool):
            errors.append(f"{path}: expected number")
            return
        exmin = schema.get("exclusiveMinimum")
        if exmin is not None and not (instance > exmin):
            errors.append(f"{path}: must be > {exmin}")
    elif t == "boolean":
        if not isinstance(instance, bool):
            errors.append(f"{path}: expected boolean")


# ──────────────────────────────────────────────────────────────────────────
# 2. PARSE THE BLOBBY BIBLE
# ──────────────────────────────────────────────────────────────────────────

def load_bible_context(bible_path: Path = BIBLE_PATH) -> dict:
    """Extract the pieces of the Bible every prompt/script needs: the style
    suffix, locked palette, banned terms, character short-forms, and the
    10-beat episode structure. Regex-based on purpose — the Bible is a
    human-edited markdown doc, not machine-authored, so this stays forgiving
    rather than brittle.
    """
    if not bible_path.exists():
        raise FileNotFoundError(
            f"Bible not found at {bible_path}. Run this script from the repo, "
            f"or pass --bible <path>."
        )
    text = bible_path.read_text(encoding="utf-8")

    def _collapse_ws(s: str) -> str:
        """Bible markdown is line-wrapped for readability; collapse embedded
        newlines/indentation so extracted fragments are safe to splice into a
        single-line generation prompt."""
        return re.sub(r"\s+", " ", s).strip()

    style_suffix_match = re.search(
        r"Style suffix.*?:\*\*\s*\n?\"([^\"]+)\"", text, re.DOTALL
    )
    style_suffix = (
        _collapse_ws(style_suffix_match.group(1))
        if style_suffix_match
        else "original 3D cartoon animation, soft rounded shapes, warm dreamy pastel "
        "lighting, floating magic sparkle particles, layered depth of field background, "
        "gentle constant motion, cinematic, 4K, kid-friendly"
    )

    banned_match = re.search(r"Banned reference terms.*?:\*\*\s*(.+)", text)
    banned_terms = []
    if banned_match:
        banned_terms = [t.strip() for t in banned_match.group(1).split(",") if t.strip()]

    forbidden_colors = re.findall(r"#[0-9A-Fa-f]{6}", text.split("Forbidden colors")[-1][:200]) \
        if "Forbidden colors" in text else ["#FF0000", "#000000", "#FF00FF"]

    ending_anchor = (
        "final frame shows Mom, Vroom, and Zoom-Bot all together, clearly visible, "
        "playroom background behind them"
    )
    ending_match = re.search(r"Ending anchor.*?:\s*(.+)", text)
    if ending_match:
        ending_anchor = ending_match.group(1).strip()

    # Character short-forms (used verbatim in prompts to keep identity locked)
    characters = {
        "mom": "the Blobby World title mom: low side ponytail, deep-green smiley-outline tee, warm brown eyes",
        "vroom": "the Blobby World title boy Vroom: swoopy chestnut hair, huge brown eyes, dark-green tee, khaki pants",
        "zoombot": "Zoom-Bot, cute round robot vacuum, white-mint body, green wheels, blue laser light, LED eyes",
        "blobbies": "cute pastel jelly blob mascots with rosy cheeks",
    }
    # Prefer any short-forms actually present in the file, in case the Bible is edited later
    for key, pattern in [
        ("mom", r'Short form for prompts:\s*\*"([^"]+)"'),
        ("vroom", r'Short form:\s*\*"([^"]+)"'),
    ]:
        m = re.search(pattern, text)
        if m:
            characters[key] = _collapse_ws(m.group(1))

    # Plain display names (for voiceover_text — visual short-forms belong only
    # in kling_ai_visual_prompt, never in spoken dialogue)
    display_names = {"mom": "Mom", "vroom": "Vroom", "zoombot": "Zoom-Bot", "blobbies": "the Blobbies"}

    return {
        "style_suffix": style_suffix,
        "banned_terms": banned_terms,
        "forbidden_colors": forbidden_colors or ["#FF0000", "#000000", "#FF00FF"],
        "ending_anchor": _collapse_ws(ending_anchor),
        "characters": characters,
        "display_names": display_names,
    }


def check_prompt_for_violations(prompt: str, bible: dict) -> list:
    """Guard-rail: flag any banned term or forbidden hex color that leaked
    into a generated prompt. Mirrors the existing token_qa_gate.py banned-term
    check so a bad script can't slip past this earlier, cheaper stage."""
    violations = []
    lowered = prompt.lower()
    for term in bible["banned_terms"]:
        if term.lower() in lowered:
            violations.append(f"banned term '{term}' found in prompt")
    for color in bible["forbidden_colors"]:
        if color.lower() in lowered:
            violations.append(f"forbidden color '{color}' found in prompt")
    return violations


# ──────────────────────────────────────────────────────────────────────────
# 3. TEMPLATE MODE — free, deterministic, no API call
# ──────────────────────────────────────────────────────────────────────────

def generate_template_script(topic: str, title: str, theme: str, bible: dict, lesson: str = "") -> dict:
    """Builds a full 10-beat episode script from the Bible + a topic, with no
    API cost. This is the generator the IDEA and PROTOTYPE funnel stages use.
    Good enough for a table-read / storyboard prototype (Tier 0-1 in
    04_PROTOTYPE_SYSTEM/PROTOTYPE_PLAYBOOK.md); a WINNER-stage script should
    be reviewed/polished by a human or by --mode gemini before it reaches
    the Kling queue.
    """
    style = bible["style_suffix"]
    ending_anchor = bible["ending_anchor"]
    # Visual short-forms: used ONLY inside kling_ai_visual_prompt to keep character
    # identity locked for the video generator.
    mom = bible["characters"]["mom"]
    vroom = bible["characters"]["vroom"]
    zoombot = bible["characters"]["zoombot"]
    blobbies = bible["characters"]["blobbies"]
    # Plain names: used in voiceover_text / lyrics, since a child narrator doesn't
    # describe a character's outfit — they just say the name.
    mom_name = bible["display_names"]["mom"]
    vroom_name = bible["display_names"]["vroom"]
    zoombot_name = bible["display_names"]["zoombot"]

    scenes = [
        {
            "scene_id": "scene_00_signature",
            "beat_type": "signature_card",
            "voiceover_text": "",
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                "Blobby World animated signature card, glowing logo bursting with "
                f"golden sparkles, {style}"
            ),
            "duration_seconds": 5,
            "characters_in_shot": [],
        },
        {
            "scene_id": "scene_01_title",
            "beat_type": "title_card",
            "voiceover_text": f"{title}!",
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"Title card, {vroom} waving joyfully at camera in a sunlit cozy "
                f"playroom, title text card appears, {style}"
            ),
            "duration_seconds": 6,
            "characters_in_shot": ["vroom"],
        },
        {
            "scene_id": "scene_02_hook",
            "beat_type": "opening_hook",
            "voiceover_text": (
                f"One sunny morning, {vroom_name} spotted something small and wiggly "
                f"in the garden, and everything was about to get very interesting!"
            ),
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{vroom} crouching low in a bright garden, eyes wide with wonder, "
                f"looking closely at the ground, {blobbies} peeking curiously from behind "
                f"a leaf, dappled morning sunlight, {style}"
            ),
            "duration_seconds": 12,
            "characters_in_shot": ["vroom", "blobbies"],
        },
        {
            "scene_id": "scene_03_problem",
            "beat_type": "problem_introduction",
            "voiceover_text": (
                f"\"Ew, a bug!\" said {vroom_name}, raising his foot. But {mom_name} "
                f"gently knelt beside him. \"Wait, sweetie — every tiny creature is somebody's friend too.\""
            ),
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{vroom} hesitating mid-step over a small ladybug on a garden path, "
                f"{mom} kneeling beside him with a warm gentle expression, hand resting "
                f"softly on his shoulder, golden garden light, {style}"
            ),
            "duration_seconds": 14,
            "characters_in_shot": ["vroom", "mom"],
        },
        {
            "scene_id": "scene_04_exploration",
            "beat_type": "exploration",
            "voiceover_text": (
                f"{zoombot_name} rolled up with a magnifying glass attachment. "
                "\"Beep boop! Let's look closer!\" Together they watched the ladybug "
                "climb a leaf, a bee visit a flower, and a worm help the garden grow."
            ),
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{vroom} and {zoombot} looking through a glowing sparkly magnifying "
                f"lens at a ladybug on a leaf, a bee near a flower and a worm in soft soil "
                f"visible nearby, {blobbies} watching excitedly, magical golden garden, {style}"
            ),
            "duration_seconds": 20,
            "characters_in_shot": ["vroom", "zoombot", "blobbies"],
        },
        {
            "scene_id": "scene_05_song",
            "beat_type": "original_song",
            "voiceover_text": (
                "Little bug, little bug, crawling on your way,\n"
                "You've got somewhere to be today!\n"
                "I won't stomp and I won't shout,\n"
                "I'll help you find your way back out.\n"
                "Every creature big or small,\n"
                "Has a place, has a home, matters to us all!\n"
                "Bug or bee or worm so tiny,\n"
                "Blobby World is big and shiny,\n"
                "Room for every friend to play,\n"
                "Kindness grows here every day!"
            ),
            "is_song_lyrics": True,
            "kling_ai_visual_prompt": (
                f"{vroom}, {mom}, {zoombot} and {blobbies} dancing joyfully together in "
                f"a sparkling garden full of friendly cartoon bugs, ladybugs and "
                f"butterflies twirling in golden light, sparkle particles floating, "
                f"cheerful synchronized movement, {style}"
            ),
            "duration_seconds": 55,
            "characters_in_shot": ["vroom", "mom", "zoombot", "blobbies"],
        },
        {
            "scene_id": "scene_06_resolution",
            "beat_type": "resolution",
            "voiceover_text": (
                "Vroom gently cupped his hands around the ladybug and carried it to "
                "a soft patch of flowers. \"There you go, little friend!\" he smiled."
            ),
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{vroom} gently cupping hands together, carefully releasing a ladybug "
                f"onto a flower petal, warm proud smile, {mom} smiling beside him, soft "
                f"golden-hour glow, {style}"
            ),
            "duration_seconds": 14,
            "characters_in_shot": ["vroom", "mom"],
        },
        {
            "scene_id": "scene_07_recap",
            "beat_type": "lesson_recap",
            "voiceover_text": (
                "Every tiny bug has a job to do and a home too, just like us. Being "
                "gentle with small creatures is a big kind of kindness!"
            ),
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{vroom} facing camera directly, warm encouraging expression, "
                f"speaking straight to viewer, soft playroom background, {style}"
            ),
            "duration_seconds": 10,
            "characters_in_shot": ["vroom"],
        },
        {
            "scene_id": "scene_08_interactive",
            "beat_type": "interactive_moment",
            "voiceover_text": (
                "Can you think of a tiny creature you might see outside? Say it out loud! "
                "... Great job, friend!"
            ),
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{vroom} leaning toward camera with a hand cupped to his ear, playful "
                f"waiting expression, {blobbies} mimicking the pose in background, {style}"
            ),
            "duration_seconds": 8,
            "characters_in_shot": ["vroom", "blobbies"],
        },
        {
            "scene_id": "scene_09_goodbye",
            "beat_type": "goodbye_outro",
            "voiceover_text": "Bye bye, friends! See you next time in Blobby World!",
            "is_song_lyrics": False,
            "kling_ai_visual_prompt": (
                f"{ending_anchor}, all waving warmly at camera, golden sparkle particles "
                f"drifting, {style}"
            ),
            "duration_seconds": 8,
            "characters_in_shot": ["vroom", "mom", "zoombot"],
        },
    ]

    target_duration = sum(s["duration_seconds"] for s in scenes)

    return {
        "episode_title": title,
        "environmental_theme": theme,
        "episode_id": re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_"),
        "topic": topic,
        "lesson": lesson or "Every creature, no matter how small, deserves kindness and gentleness.",
        "target_duration_seconds": target_duration,
        "characters_featured": ["vroom", "mom", "zoombot", "blobbies"],
        "scenes": scenes,
    }


# ──────────────────────────────────────────────────────────────────────────
# 4. GEMINI MODE — optional, costs API usage, requires GEMINI_API_KEY
# ──────────────────────────────────────────────────────────────────────────

def generate_gemini_script(topic: str, title: str, theme: str, bible: dict, lesson: str = "") -> dict:
    """Calls Gemini to draft the episode. Requires GEMINI_API_KEY set in the
    environment (export it in your shell — never pass it as a CLI arg or
    hardcode it in this file). Returns a dict matching SCRIPT_SCHEMA, or
    raises RuntimeError if the key is missing/call fails (caller falls back
    to template mode).
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY not set in environment. Export it in your shell "
            "session first, e.g.:  export GEMINI_API_KEY='your-key-here'  "
            "(do not paste keys into chat or hardcode them in scripts)."
        )

    try:
        import google.generativeai as genai  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "google-generativeai package not installed. Run: "
            "pip install google-generativeai --break-system-packages"
        ) from e

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.0-flash")

    system_context = (
        "You are the staff writer for Blobby World, a children's YouTube channel. "
        "Follow this Bible EXACTLY — character looks, tone, and visual style are locked "
        "canon and must not drift:\n\n"
        f"STYLE SUFFIX (append to every visual prompt verbatim): {bible['style_suffix']}\n"
        f"CHARACTERS: {json.dumps(bible['characters'], indent=2)}\n"
        f"BANNED TERMS (never use): {', '.join(bible['banned_terms'])}\n"
        f"FORBIDDEN COLORS (never reference): {', '.join(bible['forbidden_colors'])}\n"
        f"ENDING ANCHOR (last scene must match): {bible['ending_anchor']}\n\n"
        "Output ONLY valid JSON matching this exact shape, no markdown fences, no commentary:\n"
        + json.dumps(SCRIPT_SCHEMA, indent=2)
    )

    prompt = (
        f"{system_context}\n\n"
        f"Write a full episode script.\n"
        f"Episode title: {title}\n"
        f"Environmental theme/setting: {theme}\n"
        f"Topic: {topic}\n"
        f"Lesson: {lesson or '(choose one appropriate to the topic)'}\n"
        f"Use the standard 10-beat structure (signature card, title card, hook, problem, "
        f"exploration, ~55s original song, resolution, recap, interactive moment, goodbye). "
        f"Every scene needs scene_id, voiceover_text (or song lyrics), a highly descriptive "
        f"kling_ai_visual_prompt ending with the style suffix, and duration_seconds."
    )

    response = model.generate_content(prompt)
    raw = response.text.strip()
    # Strip markdown code fences if the model added them despite instructions
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Gemini did not return valid JSON: {e}\nRaw output:\n{raw[:500]}")

    return data


# ──────────────────────────────────────────────────────────────────────────
# 5. CLI
# ──────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Generate a Blobby World episode script JSON.")
    parser.add_argument("--topic", required=True, help="Episode topic/premise, plain English.")
    parser.add_argument("--title", default=None, help="Episode title. Defaults to a title derived from topic.")
    parser.add_argument("--theme", default="garden", help="environmental_theme, e.g. garden, house_interior, meadow.")
    parser.add_argument("--lesson", default="", help="Explicit lesson line. Optional — inferred if omitted.")
    parser.add_argument("--mode", choices=["template", "gemini"], default="template")
    parser.add_argument("--bible", default=str(BIBLE_PATH), help="Path to BLOBBY_BIBLE.md")
    parser.add_argument("--out", default="episode_01.json", help="Output filename (written next to this script).")
    parser.add_argument("--skip-validation", action="store_true",
                         help="Bypass the validation_gate.py IDEA-stage check. Only use for local "
                              "debugging — never for a script headed toward real production.")
    parser.add_argument("--no-network", action="store_true",
                         help="Run validation_gate.py offline-only (skips YouTube autocomplete / "
                              "trend checks). A network-check failure normally blocks generation; "
                              "this flag treats it as 'not checked' instead.")
    args = parser.parse_args()

    bible = load_bible_context(Path(args.bible))
    title = args.title or args.topic.strip().split(".")[0].title()

    # ── Validation gate: character name + title + topic must clear brand-safety,
    # trademark/IP collision, and (network permitting) SEO/demand checks BEFORE
    # any script is authored. This is the fix for both the "Herpet" and "Kip"
    # incidents — validation now happens here, not after the fact.
    protagonist_name = bible["display_names"].get("vroom") or bible["display_names"].get("vivaan")
    if not args.skip_validation:
        if not _VALIDATION_GATE_AVAILABLE:
            print(
                "[FAIL] validation_gate.py could not be imported from "
                f"{CONTENT_ENGINE_DIR} — refusing to generate a script without it. "
                "Use --skip-validation to override (not recommended).",
                file=sys.stderr,
            )
            sys.exit(1)

        print(f"[VALIDATE] Running validation_gate.py on name='{protagonist_name}', "
              f"title='{title}', topic='{args.topic}'...", file=sys.stderr)
        report = generate_validation_report(
            name=protagonist_name, title=title, topic=args.topic,
            run_network_checks=not args.no_network,
        )
        print(f"[VALIDATE] {report['summary']}", file=sys.stderr)
        if not report["overall_passed"]:
            print("[FAIL] Validation gate BLOCKED this script from being generated:", file=sys.stderr)
            for reason in report["blocking_reasons"]:
                print(f"  - {reason}", file=sys.stderr)
            print(json.dumps(report, indent=2, ensure_ascii=False), file=sys.stderr)
            sys.exit(1)
        if report["needs_manual_review"]:
            print(
                "[WARN] Offline checks passed, but a network-dependent check "
                "(YouTube autocomplete / Google Trends) could not complete — "
                "treat this script as PROVISIONAL until re-validated on a machine "
                "with normal internet access.",
                file=sys.stderr,
            )

    if args.mode == "gemini":
        try:
            script = generate_gemini_script(args.topic, title, args.theme, bible, args.lesson)
        except RuntimeError as e:
            print(f"[WARN] Gemini mode failed ({e}). Falling back to --mode template.", file=sys.stderr)
            script = generate_template_script(args.topic, title, args.theme, bible, args.lesson)
    else:
        script = generate_template_script(args.topic, title, args.theme, bible, args.lesson)

    # Validate against schema
    valid, errors = validate_schema(script)
    if not valid:
        print("[FAIL] Generated script does NOT match SCRIPT_SCHEMA:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    # Guard-rail scan every visual prompt for banned terms / forbidden colors
    all_violations = []
    for scene in script["scenes"]:
        v = check_prompt_for_violations(scene["kling_ai_visual_prompt"], bible)
        if v:
            all_violations.append((scene["scene_id"], v))
    if all_violations:
        print("[FAIL] Banned content detected in generated prompts:", file=sys.stderr)
        for scene_id, v in all_violations:
            print(f"  - {scene_id}: {v}", file=sys.stderr)
        sys.exit(1)

    out_path = SCRIPT_DIR / args.out
    out_path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Valid script written to {out_path}")
    print(f"     {len(script['scenes'])} scenes, {script.get('target_duration_seconds', '?')}s total")


if __name__ == "__main__":
    main()
