"""
Stage 5 — The Quality Assurance Loop (FFmpeg + Fable 5 Vision)

Extracts keyframes from a downloaded Kling MP4 and sends them, alongside the
canonical reference image, to Fable 5's vision model to verify Vroom's (and
other characters') identity across four separate axes: presence, identity,
canonical-appearance consistency, and (optionally) shot-to-shot continuity.
On failure, the beat's prompt is rewritten (by the model) and pushed back
into the Cowork retry queue for regeneration.

FAIL-CLOSED CONTRACT: this script never converts uncertainty into a PASS.
Any of the following produce status "needs_manual_review" instead of PASS or
a silent crash: a missing/unreadable reference image, a missing or corrupt
video, too few keyframe samples, an unresolvable ("unknown") character name,
a vision-API failure or timeout, a malformed/incomplete model response, a
low-confidence model verdict, or any trait the model reports it cannot
reliably evaluate ("insufficient_evidence"). A definite, high-confidence
mismatch is reported as FAIL, not softened into a review request — fail-closed
means "never turn uncertainty into PASS," not "never say FAIL." See
00_AUDIT/QA_FALSE_PASS_ROOT_CAUSE.md for the full history of why this file
looks the way it does: the original version never ran at all for ep003, and
the version that replaced it still only checked identity as one pooled
boolean per clip with no presence/identity/appearance distinction and no
continuity check at all.

Usage:
  python pipeline/qa_vision.py --beat ep001_beat_01 --video pipeline/downloads/ep001_beat_01.mp4
  python pipeline/qa_vision.py --beat ep001_beat_02 --video pipeline/downloads/ep001_beat_02.mp4 --previous-video pipeline/downloads/ep001_beat_01.mp4

Requires ANTHROPIC_API_KEY and ffmpeg on PATH.
"""

import argparse
import base64
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import llm  # noqa: E402
from clip_gate import technical_qa  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
BIBLE = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))
APPROVED = BASE / "queue" / "approved"
RETRY = BASE / "queue" / "retry"

# Phase 4 (QA_FALSE_PASS_ROOT_CAUSE.md): "insufficient frame samples" is one
# of the explicit fail-closed conditions. Two frames is the absolute floor
# for judging "consistent across the clip" at all; the project default is 4.
MIN_KEYFRAMES = 2

SUBPROCESS_TIMEOUT_SECONDS = 30
API_TIMEOUT_SECONDS = 60

# The locked traits from character_bible.json ("locks"), scored one by one
# for every character so none can be folded into a single freeform judgment.
TRAIT_NAMES = [
    "face", "skin_tone", "eyes", "hair", "top", "bottom", "shoes",
    "relative_height", "body_proportions", "accessories",
]
TRAIT_RESULTS = ["match", "mismatch", "insufficient_evidence", "not_applicable"]
CORE_TRAITS = ("face", "hair", "top")
# Did the clip actually show the scripted action / end on the scripted state?
# A clip with perfect characters doing the wrong thing breaks the story.
SHOWN = ["yes", "partly", "no", "unclear"]

# Judged PER CHARACTER inside each frame: with Mom and Viv in one shot, a
# single frame-level "hair: match" could not say whose hair. Also asks for a
# headcount, since video models clone characters in group shots.
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "frame_verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "frame_index": {"type": "integer"},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                    "duplicate_characters": {"type": "boolean"},
                    "characters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "present": {"type": "boolean"},
                                "identity_correct": {"type": ["boolean", "null"]},
                                "traits": {
                                    "type": "object",
                                    "properties": {t: {"type": "string", "enum": TRAIT_RESULTS}
                                                   for t in TRAIT_NAMES},
                                    "required": TRAIT_NAMES,
                                    "additionalProperties": False,
                                },
                                "issues": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["name", "present", "identity_correct", "traits", "issues"],
                            "additionalProperties": False,
                        },
                    },
                    "issues": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["frame_index", "confidence", "duplicate_characters",
                             "characters", "issues"],
                "additionalProperties": False,
            },
        },
        "dream_world_ok": {"type": "boolean"},
        "anatomical_origin_ok": {"type": "boolean"},
        "prop_autonomy_ok": {"type": "boolean"},
        "pose_logic_ok": {"type": "boolean"},
        "action_shown": {"type": "string", "enum": SHOWN},
        "end_state_shown": {"type": "string", "enum": SHOWN},
        "flows_for_age_4_5": {"type": "string", "enum": ["yes", "no", "unclear"]},
        "flow_note": {"type": "string"},
        "story_issues": {"type": "array", "items": {"type": "string"}},
        "prompt_rewrite": {"type": ["string", "null"]},
    },
    "required": ["frame_verdicts", "dream_world_ok", "anatomical_origin_ok",
                 "prop_autonomy_ok", "pose_logic_ok", "action_shown",
                 "end_state_shown", "flows_for_age_4_5", "flow_note", "story_issues", "prompt_rewrite"],
    "additionalProperties": False,
}

# Phase 7: shot-to-shot continuity between adjacent beats — a separate,
# smaller check, optional (only run when a previous beat's video is given).
CONTINUITY_SCHEMA = {
    "type": "object",
    "properties": {
        "consistent": {"type": "boolean"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "issues": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["consistent", "confidence", "issues"],
    "additionalProperties": False,
}


class QANeedsManualReview(Exception):
    """Raised for any condition the QA system cannot confidently resolve.

    Caught exactly once, at the top of process(), and converted into a
    recorded "needs_manual_review" status. Never caught-and-ignored, never
    allowed to become a silent PASS.

    `unavailable=True` means the checker itself could not run (usage limit,
    not signed in, network): the clip was not judged, so it can simply be
    re-checked later without a human decision.
    """

    def __init__(self, message: str, unavailable: bool = False):
        super().__init__(message)
        self.unavailable = unavailable


def _image_block(path: Path, media_type: str) -> dict:
    """API image block; '_path' lets the Claude Code backend open the file
    instead (stripped before anything is sent to the API)."""
    return {"type": "image", "_path": str(path),
            "source": {"type": "base64", "media_type": media_type,
                       "data": base64.standard_b64encode(Path(path).read_bytes()).decode()}}


def _ask(content: list[dict], schema: dict, what: str) -> dict:
    """Send one QA question via the configured backend; returns parsed JSON.
    Failing to get an answer at all is QANeedsManualReview(unavailable=True)."""
    if llm.backend(CONFIG) == "claude_code":
        labelled, texts, label = [], [], "image"
        for block in content:
            if block["type"] == "text":
                texts.append(block["text"])
                label = block["text"].rstrip(":")
            else:
                labelled.append((label, Path(block["_path"])))
        prompt = llm.image_list_text(labelled) + "\n\n" + "\n".join(texts)
        settings = CONFIG.get("llm") or {}
        try:
            return llm.claude_code_json(prompt, schema, [p for _, p in labelled],
                                        model=settings.get("model"),
                                        timeout=int(settings.get("timeout_seconds", 900)))
        except llm.LLMUnavailable as e:
            raise QANeedsManualReview(f"{what} could not run: {e}", unavailable=True)

    import anthropic
    client = anthropic.Anthropic()
    models = CONFIG["models"]
    api_content = [{k: v for k, v in b.items() if k != "_path"} for b in content]
    try:
        response = client.beta.messages.create(
            model=models["qa_vision"],
            max_tokens=models["max_tokens_vision"],
            betas=[models["fallback_beta"]],
            fallbacks=[{"model": models["fallback"]}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": api_content}],
            timeout=API_TIMEOUT_SECONDS,
        )
    except Exception as e:
        # Any API-layer failure (network, auth, rate limit, timeout, server
        # error, model unavailable) is fail-closed, not fail-open.
        raise QANeedsManualReview(f"{what} API call failed: {e}", unavailable=True)

    if response.stop_reason == "refusal":
        raise QANeedsManualReview(f"{what} request was declined by safety classifiers")

    try:
        text_block = next(b.text for b in response.content if b.type == "text")
        return json.loads(text_block)
    except (StopIteration, json.JSONDecodeError) as e:
        raise QANeedsManualReview(f"{what} response missing/invalid JSON text block: {e}")


def extract_keyframes(video: Path, count: int) -> list[Path]:
    """Extract `count` evenly spaced frames with ffmpeg."""
    if count < MIN_KEYFRAMES:
        raise QANeedsManualReview(
            f"qa.keyframes_per_clip={count} is below the minimum of {MIN_KEYFRAMES} "
            f"required to judge consistency across a clip")
    if not video.exists():
        raise QANeedsManualReview(f"video file not found: {video}")

    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(video)],
            capture_output=True, text=True, check=True, timeout=SUBPROCESS_TIMEOUT_SECONDS)
        duration = float(probe.stdout.strip())
    except subprocess.TimeoutExpired as e:
        raise QANeedsManualReview(f"ffprobe timed out on {video.name}: {e}")
    except (subprocess.CalledProcessError, ValueError) as e:
        raise QANeedsManualReview(f"ffprobe failed on {video.name}: {e}")

    tmpdir = Path(tempfile.mkdtemp(prefix="blobby_qa_"))
    frames = []
    for i in range(count):
        ts = duration * (i + 0.5) / count
        frame = tmpdir / f"frame_{i}.jpg"
        try:
            subprocess.run(
                ["ffmpeg", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(video),
                 "-frames:v", "1", "-q:v", "2", str(frame), "-y"],
                check=True, timeout=SUBPROCESS_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as e:
            raise QANeedsManualReview(f"ffmpeg timed out extracting frame {i} from {video.name}: {e}")
        except subprocess.CalledProcessError as e:
            raise QANeedsManualReview(f"ffmpeg frame extraction failed on {video.name}: {e}")
        if not frame.exists():
            raise QANeedsManualReview(f"ffmpeg reported success but frame {i} was not written")
        frames.append(frame)
    return frames


def extract_last_frame_at(video: Path) -> Path:
    """Extract the last frame of `video` (for Phase 7 continuity checks)."""
    if not video.exists():
        raise QANeedsManualReview(f"video file not found: {video}")
    tmpdir = Path(tempfile.mkdtemp(prefix="blobby_qa_continuity_"))
    out = tmpdir / "last_frame.jpg"
    try:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-sseof", "-0.5", "-i", str(video),
             "-update", "1", "-frames:v", "1", "-q:v", "2", str(out), "-y"],
            check=True, timeout=SUBPROCESS_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as e:
        raise QANeedsManualReview(f"ffmpeg timed out extracting last frame from {video.name}: {e}")
    except subprocess.CalledProcessError as e:
        raise QANeedsManualReview(f"ffmpeg last-frame extraction failed on {video.name}: {e}")
    if not out.exists():
        raise QANeedsManualReview(f"ffmpeg reported success but last frame was not written for {video.name}")
    return out


def extract_first_frame_at(video: Path) -> Path:
    """Extract the first frame of `video` (for Phase 7 continuity checks)."""
    if not video.exists():
        raise QANeedsManualReview(f"video file not found: {video}")
    tmpdir = Path(tempfile.mkdtemp(prefix="blobby_qa_continuity_"))
    out = tmpdir / "first_frame.jpg"
    try:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video),
             "-frames:v", "1", "-q:v", "2", str(out), "-y"],
            check=True, timeout=SUBPROCESS_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as e:
        raise QANeedsManualReview(f"ffmpeg timed out extracting first frame from {video.name}: {e}")
    except subprocess.CalledProcessError as e:
        raise QANeedsManualReview(f"ffmpeg first-frame extraction failed on {video.name}: {e}")
    if not out.exists():
        raise QANeedsManualReview(f"ffmpeg reported success but first frame was not written for {video.name}")
    return out


def _load_reference_image() -> dict:
    """Load the canonical reference image named by config.json's qa.reference_image.

    The previous version of this file never loaded any reference image at
    all, so vision_qa() could only judge a clip's self-consistency against
    its own frames, never true fidelity to canon. Missing/unreadable
    reference image is fail-closed, not skipped.
    """
    ref_name = CONFIG["qa"].get("reference_image")
    if not ref_name:
        raise QANeedsManualReview("config.json qa.reference_image is not set")
    ref_path = (BASE.parent / ref_name)
    if not ref_path.exists():
        raise QANeedsManualReview(f"reference image not found: {ref_path}")
    try:
        data = ref_path.read_bytes()
    except OSError as e:
        raise QANeedsManualReview(f"reference image unreadable: {ref_path}: {e}")
    media_type = "image/png" if ref_path.suffix.lower() == ".png" else "image/jpeg"
    return {
        "type": "image",
        "_path": str(ref_path),
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.standard_b64encode(data).decode(),
        },
    }


def _resolve_expected_characters(beat_characters: list[str]) -> list[dict]:
    """Resolve each name in beat_characters to its canonical bible entry,
    matching on `name` OR any `aliases` entry (case-insensitive).

    Needed since the VROOM_CANON_MIGRATION.md rename (Herpet -> Vroom) only
    updated the bible and active production files - historical beats (e.g.
    ep003) still list "Herpet" in beat["characters"] by design (their
    production logs were not rewritten). The canonical visual/reference
    image is unchanged by the rename, so matching a legacy name to the
    current bible entry is correct, not a compromise. Phase 3
    (VROOM_CANON_MIGRATION.md): internally this resolves "Herpet" to the
    Vroom entry; everything the model is told and everything this script
    prints refers to the character only by its current canonical `name`
    ("Vroom"), never by the legacy alias.

    Phase 4: a name that resolves to nothing (neither a canonical name nor a
    known alias) is an "unknown character" - fail-closed, not silently
    dropped from the expected list, since dropping it would let a beat pass
    a check that never actually evaluated one of its named characters.
    """
    beat_chars_lower = [c.lower() for c in beat_characters]
    resolved = []
    unresolved = []
    for name in beat_characters:
        match = None
        for k in BIBLE["characters"]:
            entry = BIBLE["characters"][k]
            if entry["name"].lower() == name.lower() or \
               name.lower() in [a.lower() for a in entry.get("aliases", [])]:
                match = entry
                break
        if match is None:
            unresolved.append(name)
        elif match not in resolved:
            resolved.append(match)
    if unresolved:
        raise QANeedsManualReview(f"unknown character(s) not found in character_bible.json: {unresolved}")
    return resolved


def _commonsense_rules() -> str:
    """The shared everyday-logic knowledge (commonsense.json), so a new card applies to clips too."""
    import world_model
    return world_model.rules_text()


def vision_qa(beat: dict, frames: list[Path]) -> dict:
    # Resolve/validate characters BEFORE touching the API client, so an
    # unknown-character beat fails fast on a pure lookup error rather than
    # requiring a live API/import to even reach that check.
    expected = _resolve_expected_characters(beat["characters"])

    # Present the model with ONLY the canonical name, never the legacy alias
    # list, so nothing in the prompt or the eventual response can surface
    # "Herpet" as the displayed identity (Phase 3).
    expected_for_prompt = [
        {k: v for k, v in entry.items() if k not in ("aliases", "canon_note")}
        for entry in expected
    ]

    content = [
        {"type": "text", "text": "REFERENCE — canonical appearance (ground truth, do not deviate from this):"},
        _load_reference_image(),
    ]
    sheet = BASE.parent / CONFIG["qa"].get("character_sheet", "branding/character_sheet.png")
    if sheet.exists():
        content += [
            {"type": "text", "text": "REFERENCE — full-body character sheet (outfit, shoes, relative heights):"},
            _image_block(sheet, "image/png"),
        ]
    # Per-character screenshots (e.g. exported from Muse's saved references):
    # branding/characters/<key>/*.png|jpg, up to 3 per character.
    for entry in expected:
        key, full = canon.resolve(entry["name"], BIBLE)
        # Folder may be named after the key or any alias spelling (e.g. an
        # older "flamewhelp/" folder for Flamewelp).
        roots = [BASE.parent / "branding" / "characters" / n
                 for n in dict.fromkeys([key] + [canon._key(a) for a in full.get("aliases", [])])]
        shots = sorted(p for d in roots if d.is_dir() for p in d.glob("*")
                       if p.suffix.lower() in (".png", ".jpg", ".jpeg"))[:3]
        for shot in shots:
            content += [
                {"type": "text", "text": f"REFERENCE — {entry['name']} ({shot.stem}):"},
                _image_block(shot, "image/png" if shot.suffix.lower() == ".png" else "image/jpeg"),
            ]
    for i, frame in enumerate(frames):
        content.append({"type": "text", "text": f"CLIP FRAME {i} — verify against the reference above:"})
        content.append(_image_block(frame, "image/jpeg"))
    content.append({
        "type": "text",
        "text": (
            "These are keyframes from a generated animation clip for a children's "
            "video, plus REFERENCE images showing the true canonical appearance of "
            "the brand's characters. Refer to characters ONLY by these canonical "
            f"names: {', '.join(e['name'] for e in expected)} - older production "
            "material may use other names for the same characters.\n\n"
            "For EACH CLIP FRAME, judged independently against the REFERENCE images "
            "(not against the other clip frames):\n"
            "  - duplicate_characters: true if ANY character appears more than once "
            "(two Moms, a second boy, a cloned robot).\n"
            "  - characters: one entry for EVERY expected character, in the order "
            "listed below, each with:\n"
            "      present: is this character in the frame?\n"
            "      identity_correct: is it clearly the SAME individual as the reference "
            "(not just 'a boy' or 'a woman')? null if not present.\n"
            "      traits: for each of face, skin_tone, eyes, hair, top, bottom, shoes, "
            "relative_height (size compared to the other characters per the SIZE "
            "rules), body_proportions (age/build) and accessories: 'match', "
            "'mismatch' (visibly differs from the lock or reference), "
            "'insufficient_evidence' (not visible enough to judge, e.g. legs out "
            "of frame) or 'not_applicable' (e.g. relative_height with only one "
            "character in frame).\n"
            "      issues: short concrete descriptions of any mismatch.\n"
            "  - confidence: 'low' if the frame is blurry, dark, tiny or otherwise "
            "hard to judge. Use 'low' honestly; the clip is then looked at again more closely.\n\n"
            "CHARACTER LOCKS (exact canon; any visible deviation is a mismatch):\n"
            + "\n".join(canon.lock_text(e["name"], BIBLE) for e in expected)
            + ("\n" + (canon.height_line([e["name"] for e in expected], BIBLE) or ""))
            + f"\n\nGENERATION PROMPT USED:\n{beat.get('prompt') or beat['kling_prompt']}\n\n"
            + (f"SCRIPTED SHOT (the story needs exactly this):\n- action: {beat['action']}\n"
               f"- must end on: {beat.get('end_state', '')}\n"
               "Report action_shown: did the frames clearly show this action, so a "
               "3-year-old could follow it with the sound off ('yes'), only some of it or "
               "something else alongside it ('partly'), or not at all / a different action "
               "('no')? end_state_shown: does the clip end in that state (the next shot "
               "continues from it)? Use 'unclear' honestly when the frames can't tell. "
               "story_issues: what the clip shows instead, concretely (e.g. 'Viv dances "
               "instead of flicking the switch').\n\n"
               if beat.get("action") else
               "No scripted action given: report action_shown and end_state_shown as "
               "'yes' and story_issues as [].\n\n")
            + "CREATIVE FREEDOM: this is a children's cartoon, so silly, surprising or different-from-the-script "
            "is welcome and must not be marked down just for differing. flows_for_age_4_5: 'yes' if a 4-5-year-old "
            "would follow what happens and why in this clip (even if it differs from the script, or is not strictly "
            "realistic) and the ending can lead into a next shot; 'no' ONLY if a child would be confused (an effect "
            "with no visible cause, a character acting against the scene, an ending that contradicts what just "
            "happened); 'unclear' if the frames cannot tell. flow_note: one sentence why.\n\n"
            "Also report:\n"
            "- anatomical_origin_ok: true if any puffs, smoke, clouds, gas or sparks emerge strictly from the character's open mouth/snout. False if smoke/gas/puffs appear to emerge from blankets, bedding, clothing, groin, abdomen, lower body, or rear.\n"
            "- prop_autonomy_ok: true if characters hold and use their own individual props (e.g. toothbrush). False if characters cross-brush (e.g. one character shoving their brush into another character's mouth) unless specifically scripted as assisted care.\n"
            "- pose_logic_ok: true if characters follow everyday common sense (the rules listed below). False if characters are sleeping while standing upright, sleeping while holding toothbrushes/active props, or brushing teeth while sitting in bed instead of at a washbasin/sink.\n"
            + _commonsense_rules() + "\n"
            "- dream_world_ok: whether the overall clip meets the dream-world standard (warm lighting, sparkle particles, depth layers, no dark/scary/off-model content) - a clip-level judgment.\n"
            "If any frame has a real (not just uncertain) mismatch or duplicate, "
            "write prompt_rewrite: the same generation prompt with the fix made "
            "explicit (keep its structure, action and character locks). "
            "Otherwise prompt_rewrite must be null."
        ),
    })

    verdict = _ask(content, VERDICT_SCHEMA, "vision QA")

    # Schema-level validation even though output_config should enforce this —
    # a provider-side schema bug or partial response must not silently pass.
    req_keys = ("frame_verdicts", "dream_world_ok", "anatomical_origin_ok", "prop_autonomy_ok", "pose_logic_ok")
    if any(k not in verdict for k in req_keys):
        raise QANeedsManualReview(f"vision response missing required fields: {verdict!r}")
    if len(verdict["frame_verdicts"]) != len(frames):
        raise QANeedsManualReview(
            f"vision response returned {len(verdict['frame_verdicts'])} frame "
            f"verdicts for {len(frames)} frames sent")

    return verdict


def continuity_qa(prev_frame: Path, curr_frame: Path) -> dict:
    """Phase 7: compare the last frame of the previous beat against the
    first frame of this beat for shot-to-shot continuity (clothing, colors,
    hair, body proportions, facial appearance, accessories, environment,
    props). Optional - only called when a previous beat's video is supplied,
    since not every beat is adjacent to another in the same scene."""
    content = [
        {"type": "text", "text": "PREVIOUS BEAT — last frame:"},
        _image_block(prev_frame, "image/jpeg"),
        {"type": "text", "text": "CURRENT BEAT — first frame:"},
        _image_block(curr_frame, "image/jpeg"),
        {"type": "text", "text": (
            "These two frames are the end of one shot and the start of the very "
            "next shot in the same children's animated episode. Where the "
            "screenplay implies continuity (same scene, no explicit time/location "
            "jump), a severe UNEXPLAINED change between them is a real defect. "
            "Report consistent=false only for a clear, severe, unexplained change "
            "in: clothing, colors, hair, body proportions, facial appearance, "
            "accessories, environment/set, or props. Minor motion or lighting "
            "differences from the camera continuing to move are normal and are "
            "NOT inconsistencies. Report confidence='low' if you cannot tell "
            "whether a change is a real defect or an intentional scene change - "
            "this will route to manual human review rather than an automatic "
            "pass or fail."
        )},
    ]

    verdict = _ask(content, CONTINUITY_SCHEMA, "continuity QA")

    if "consistent" not in verdict or "confidence" not in verdict:
        raise QANeedsManualReview(f"continuity response missing required fields: {verdict!r}")

    return verdict


# The checker answering "I could not open/see the images" is the checker being
# down, not the clip being bad. Seen on ep007 (5 of its 6 QA rejections): the
# model said it could not open the frame files, reported every character as
# absent, and the take was scored a failure, so Muse credits were spent
# regenerating clips that were never judged. Real messages from the log:
_BLIND = re.compile(
    r"(\b(could not|couldn't|cannot|can't|unable to|not able to|not accessible|inaccessible)\b"
    r"[^.;]{0,60}\b(open|opened|access|accessed|view|viewed|see|inspect|inspected|read|load|loaded|verified?)\b"
    r"|\b(not accessible|inaccessible) for (visual )?inspection\b"
    r"|\bunavailable for (visual )?inspection\b|\b(frame|image|file)s? (is |are )?unavailable\b"
    r"|\bonly through local (windows )?(file )?paths?\b|\bnot visually inspect)", re.I)
_PICTURE = re.compile(r"\b(image|file|path|frame|picture|reference|visual|visually|inspect\w*)\b", re.I)


def checker_was_blind(verdict: dict) -> list[str]:
    """Messages in a vision verdict that say the checker could not see the
    pictures. Empty means it did look; any hit means the take was not judged."""
    texts = list(verdict.get("story_issues") or [])
    for fv in verdict.get("frame_verdicts") or []:
        texts += list(fv.get("issues") or [])
        for c in fv.get("characters") or []:
            texts += list(c.get("issues") or [])
    return [t for t in texts if isinstance(t, str) and _BLIND.search(t) and _PICTURE.search(t)]


def _has_visual_reference(entry: dict) -> bool:
    """True if branding/characters/<key>/ holds a reference picture for this character."""
    key, full = canon.resolve(entry["name"], BIBLE)
    roots = [BASE.parent / "branding" / "characters" / n
             for n in dict.fromkeys([key] + [canon._key(a) for a in full.get("aliases", [])])]
    return any(p.suffix.lower() in (".png", ".jpg", ".jpeg") for d in roots if d.is_dir() for p in d.glob("*"))


def provisional_names(entries: list[dict]) -> set[str]:
    """Characters whose canon is only a provisional text checklist with no reference picture (Flamewelp:
    the bible says 'Muse's saved screenshots are the real reference'). Colour and shape differences from a
    guess must never fail a shot; the same-in-every-scene check is the cut reviewer's job."""
    return {e["name"].lower() for e in entries
            if e.get("qa_soft") or (e.get("provisional") and not _has_visual_reference(e))}


def _rollup(verdict: dict, expected: list[str] | None = None,
            may_be_absent: set[str] | None = None,
            check_story: bool = False, provisional: set[str] | None = None) -> tuple[str, list[str]]:
    """Beat-level result from per-frame, per-character verdicts. Returns
    ('pass' | 'fail' | 'needs_manual_review', issues).

    Worst-of, never mean-of: a definite problem on ANY character in ANY frame
    is FAIL (absent, wrong identity, trait mismatch, duplicate). If nothing
    failed but something could not be judged (low confidence, insufficient
    evidence, an expected character missing from the response), the result
    is NEEDS_MANUAL_REVIEW. Only a clean, confident verdict is PASS.

    `may_be_absent`: characters that enter or exit during the shot; they may
    be missing from some frames but must appear in at least one."""
    issues = []
    any_fail = False
    any_uncertain = False
    may_be_absent = {n.lower() for n in (may_be_absent or set())}
    provisional = {n.lower() for n in (provisional or set())}
    seen_present: dict[str, bool] = {}
    core_seen: set[tuple[str, str]] = set()

    for fv in verdict["frame_verdicts"]:
        frame_issues = list(fv.get("issues", []))
        if fv.get("duplicate_characters"):
            any_fail = True
            frame_issues.append("duplicate/cloned character in frame")

        reported = {c["name"].lower(): c for c in fv.get("characters", [])}
        for name in expected or [c["name"] for c in fv.get("characters", [])]:
            cv = reported.get(name.lower())
            if cv is None:
                any_uncertain = True
                frame_issues.append(f"{name}: not reported by the checker")
                continue
            seen_present[name] = seen_present.get(name, False) or cv["present"]
            prefix = f"{name}: "
            frame_issues.extend(prefix + i for i in cv.get("issues", []))
            if not cv["present"]:
                if name.lower() not in may_be_absent:
                    any_fail = True
                    frame_issues.append(prefix + "not present in frame")
                continue
            if cv["identity_correct"] is False and name.lower() in provisional:
                frame_issues.append(prefix + "identity differs from the soft canon (not blocking)")
            elif cv["identity_correct"] is False:
                any_fail = True
                frame_issues.append(prefix + "identity does not match reference")
            elif cv["identity_correct"] is None:
                any_uncertain = True
                frame_issues.append(prefix + "identity not reported despite present=true")
            for trait, result in cv["traits"].items():
                if result == "mismatch" and name.lower() in provisional:
                    frame_issues.append(prefix + f"{trait} differs from the provisional canon "
                                                 "(no reference picture; not blocking)")
                elif result == "mismatch":
                    any_fail = True
                    frame_issues.append(prefix + f"{trait} mismatch vs canon")
                elif result in ("match", "not_applicable") and trait in CORE_TRAITS:
                    core_seen.add((name, trait))

        if fv["confidence"] == "low":
            any_uncertain = True
            frame_issues.append("low confidence overall for this frame")

        if frame_issues:
            issues.extend(f"frame {fv['frame_index']}: {i}" for i in frame_issues)

    for name, present in seen_present.items():
        if not present:
            any_fail = True
            issues.append(f"{name}: never appears in the clip")
        elif name.lower() not in provisional:
            # Face/hair/top may be hidden in some frames (turned away), but
            # must be confirmed in at least one, or identity is unproven.
            # Legs, shoes and height are often legitimately out of frame.
            for trait in CORE_TRAITS:
                if (name, trait) not in core_seen:
                    any_uncertain = True
                    issues.append(f"{name}: {trait} never clearly visible to confirm")

    if not verdict.get("dream_world_ok", True):
        any_fail = True
        issues.append("dream-world standard not met (lighting/sparkle/depth/tone)")

    if not verdict.get("anatomical_origin_ok", True):
        any_fail = True
        issues.append("anatomical origin violation (smoke/gas/puff must originate strictly from mouth/snout)")

    if not verdict.get("prop_autonomy_ok", True):
        any_fail = True
        issues.append("prop autonomy violation (characters must hold/use their own props, no cross-brushing)")

    if not verdict.get("pose_logic_ok", True):
        any_fail = True
        issues.append("pose logic violation (sleeping upright, sleeping while holding props, or illogical activity pose)")

    if check_story:
        detail = "; ".join(verdict.get("story_issues") or []) or "not as scripted"
        if len(detail) > 300:
            detail = detail[:297].rsplit(" ", 1)[0] + "..."
        explained = False
        flows = verdict.get("flows_for_age_4_5")
        for key, label in (("action_shown", "action not shown"),
                           ("end_state_shown", "ending not as scripted")):
            shown = verdict.get(key, "unclear")
            if shown in ("no", "partly"):
                if flows == "yes":  # creative freedom: a variation a 4-5-year-old follows is accepted
                    issues.append(f"creative variation accepted ({label}): {detail}")
                else:
                    any_fail = True  # a child can't follow a shot that shows the wrong thing
                    issues.append(label if explained else f"{label}: {detail}")
                explained = True  # say what happened once; it goes to Muse as a correction
            elif shown != "yes":
                if flows == "yes":
                    issues.append(f"{label}: unclear from the frames (accepted: it flows)")
                else:
                    any_uncertain = True
                    issues.append(f"{label}: unclear from the frames")
        if flows == "no":
            any_fail = True
            issues.append("does not flow for a 4-5-year-old: " + (verdict.get("flow_note") or "confusing"))

    if any_fail:
        return "fail", issues
    if any_uncertain:
        return "needs_manual_review", issues
    return "pass", issues


def process(beat_id: str, video: Path, previous_video: Path | None = None) -> str:
    """Returns one of: 'qa_passed', 'retry', 'qa_failed_final', 'needs_manual_review'.

    `previous_video`, when given, enables the Phase 7 continuity check
    against the previous beat's last frame. It is optional and additive:
    omitting it runs exactly the identity/appearance check described above,
    same as before continuity support existed."""
    beat_file = APPROVED / f"{beat_id}.json"
    if not beat_file.exists():
        print(f"NEEDS_MANUAL_REVIEW - {beat_id}: no approved queue entry found")
        return "needs_manual_review"

    beat = json.loads(beat_file.read_text(encoding="utf-8-sig"))

    def _mark_needs_review(reason: str, unavailable: bool = False) -> str:
        beat["status"] = "needs_manual_review"
        beat["qa_error"] = reason
        if unavailable:
            beat["qa_unavailable"] = True  # not judged: safe to re-check later
        else:
            beat.pop("qa_unavailable", None)
        beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"NEEDS_MANUAL_REVIEW - {beat_id}: {reason}")
        return "needs_manual_review"

    # Level 1 (technical) runs first: a missing, corrupt, black, frozen or
    # wrong-length clip is regenerated without spending a vision-model call.
    try:
        tech_verdict, tech_issues = technical_qa(video, CONFIG.get("qa", {}).get("technical"))
    except Exception as e:  # fail closed, never leave the beat status untouched
        return _mark_needs_review(f"technical QA error: {type(e).__name__}: {e}")
    if tech_verdict == "needs_manual_review":
        return _mark_needs_review("technical QA could not run: " + "; ".join(tech_issues))
    if tech_verdict != "pass":
        print(f"TECHNICAL FAIL - {beat_id}: {tech_issues}")
        beat["attempts"] = beat.get("attempts", 0) + 1
        beat["qa_issues"] = [f"technical: {i}" for i in tech_issues]
        if beat["attempts"] > CONFIG["qa"]["max_regeneration_attempts"]:
            beat["status"] = "qa_failed_final"
            beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
            return "qa_failed_final"
        beat["status"] = "retry"  # same prompt: the clip was broken, not the prompt
        RETRY.mkdir(parents=True, exist_ok=True)
        (RETRY / f"{beat_id}.json").write_text(
            json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        return "retry"

    try:
        print(f"Extracting {CONFIG['qa']['keyframes_per_clip']} keyframes from {video.name}...")
        frames = extract_keyframes(video, CONFIG["qa"]["keyframes_per_clip"])

        via = ("Claude Code (subscription)" if llm.backend(CONFIG) == "claude_code"
               else f"API {CONFIG['models']['qa_vision']}")
        print(f"Vision QA via {via}...")
        verdict = vision_qa(beat, frames)
        blind = checker_was_blind(verdict)
        if blind:  # not judged: re-check the same take later, never regenerate it
            raise QANeedsManualReview("the vision checker could not see the frames: "
                                      + "; ".join(blind)[:300], unavailable=True)

        continuity_result = None
        if previous_video is not None:
            print(f"Continuity QA against {previous_video.name}...")
            prev_last = extract_last_frame_at(previous_video)
            curr_first = extract_first_frame_at(video)
            continuity_result = continuity_qa(prev_last, curr_first)
    except QANeedsManualReview as e:
        return _mark_needs_review(str(e), unavailable=e.unavailable)
    except Exception as e:
        # Catch-all is intentional and is the fail-closed backstop: an
        # exception type nobody anticipated must still not fall through to
        # "beat status unchanged" (which is how the original bug hid).
        return _mark_needs_review(f"unexpected error: {type(e).__name__}: {e}")

    expected_names = [e["name"] for e in _resolve_expected_characters(beat["characters"])]
    moving = set()
    for n in (beat.get("enters") or []) + (beat.get("exits") or []):
        try:
            moving.add(canon.canonical_name(n, BIBLE))
        except KeyError:
            pass
    def decide(v: dict) -> tuple[str, list[str]]:
        result, found = _rollup(v, expected_names, moving, check_story=bool(beat.get("action")),
                                provisional=provisional_names(_resolve_expected_characters(beat["characters"])))
        if continuity_result is not None:
            if continuity_result["confidence"] == "low":
                found.append("continuity: low confidence comparing to previous beat (noted, not blocking)")
            elif not continuity_result["consistent"]:
                result = "fail"
                found.extend(f"continuity: {i}" for i in continuity_result["issues"])
        return result, found

    outcome, issues = decide(verdict)
    if outcome == "needs_manual_review":
        # No human in the loop: an unsure checker looks again with more frames; if it is still unsure
        # the shot is regenerated, never parked waiting for a person.
        print("Vision QA unsure: taking a second, denser look...")
        try:
            denser = extract_keyframes(video, CONFIG["qa"]["keyframes_per_clip"] + 4)
            second = vision_qa(beat, denser)
            if not checker_was_blind(second):
                verdict = second
                outcome, issues = decide(second)
        except QANeedsManualReview as e:
            return _mark_needs_review(str(e), unavailable=e.unavailable)
        if outcome == "needs_manual_review":
            outcome = "fail"
            issues.append("could not be confirmed after two looks; regenerating")

    if outcome == "pass":
        beat["status"] = "qa_passed"
        beat["video_file"] = str(video)
        # Every verdict names its judge; clip_gate refuses a pass without one
        # (ep007: flawed shots sailed through while the checker was a blind
        # fallback and nothing recorded who had judged them).
        beat["judged_by"] = (llm.last_answer_via() if llm.backend(CONFIG) == "claude_code"
                             else "anthropic_api")
        beat.pop("qa_error", None)
        beat.pop("qa_unavailable", None)
        beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"PASS - {beat_id} approved for final compile")
        return "qa_passed"

    print(f"FAIL - issues: {issues}")
    beat["attempts"] += 1
    if beat["attempts"] > CONFIG["qa"]["max_regeneration_attempts"]:
        beat["status"] = "qa_failed_final"
        beat["qa_issues"] = issues
        beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Max attempts reached - manual review needed for {beat_id}")
        return "qa_failed_final"

    beat["status"] = "retry"
    if verdict["prompt_rewrite"]:
        beat["kling_prompt"] = verdict["prompt_rewrite"]
        if "prompt" in beat:
            beat["prompt"] = verdict["prompt_rewrite"]
    beat["qa_issues"] = issues
    RETRY.mkdir(parents=True, exist_ok=True)
    (RETRY / f"{beat_id}.json").write_text(
        json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
    beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Rewritten prompt pushed to retry queue (attempt {beat['attempts']})")
    return "retry"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--previous-video", default=None,
                     help="optional: previous beat's video, enables Phase 7 continuity check")
    args = ap.parse_args()
    prev = Path(args.previous_video) if args.previous_video else None
    result = process(args.beat, Path(args.video), previous_video=prev)
    sys.exit(0 if result == "qa_passed" else 1)


if __name__ == "__main__":
    main()
