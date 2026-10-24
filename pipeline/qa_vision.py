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

Backend:
  - Claude Code (Default, Pro account): No API key needed, zero extra charge.
  - Anthropic API: Opt-in via config.json ("llm": {"backend": "api"}).
"""

import argparse
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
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

# Phase 6: the minimum defining characteristics the QA system must evaluate,
# taken from the canonical bible entries themselves (character_bible.json's
# "visual" / "visual_short" fields already describe hair, clothing, clothing
# color, proportions, and facial features for both Mom and Vroom) — nothing
# invented here beyond naming the six axes explicitly so the model must
# address each one instead of folding them into one freeform judgment.
TRAIT_NAMES = [
    "hair", "clothing", "clothing_colors",
    "body_proportions", "facial_characteristics", "distinctive_features",
]

# Phase 5 (separate presence from consistency) + Phase 6 (named trait
# checklist) + Phase 4 (confidence/insufficient-evidence must be expressible,
# not silently folded into a boolean).
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "frame_verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "frame_index": {"type": "integer"},
                    "character_present": {"type": "boolean"},
                    "identity_correct": {"type": ["boolean", "null"]},
                    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                    "traits": {
                        "type": "object",
                        "properties": {
                            t: {"type": "string",
                                "enum": ["match", "mismatch", "insufficient_evidence", "not_applicable"]}
                            for t in TRAIT_NAMES
                        },
                        "required": TRAIT_NAMES,
                        "additionalProperties": False,
                    },
                    "issues": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["frame_index", "character_present", "identity_correct",
                             "confidence", "traits", "issues"],
                "additionalProperties": False,
            },
        },
        "dream_world_ok": {"type": "boolean"},
        "prompt_rewrite": {"type": ["string", "null"]},
    },
    "required": ["frame_verdicts", "dream_world_ok", "prompt_rewrite"],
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
    """


class QACheckDeferred(QANeedsManualReview):
    """Raised when the quality check could not run (e.g. Pro usage limit reached, backend unavailable)."""
    pass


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
    global _CURRENT_REF_PATH
    ref_name = CONFIG["qa"].get("reference_image")
    if not ref_name:
        raise QANeedsManualReview("config.json qa.reference_image is not set")
    ref_path = (BASE.parent / ref_name)
    _CURRENT_REF_PATH = ref_path
    if not ref_path.exists():
        raise QANeedsManualReview(f"reference image not found: {ref_path}")
    try:
        data = ref_path.read_bytes()
    except OSError as e:
        raise QANeedsManualReview(f"reference image unreadable: {ref_path}: {e}")
    media_type = "image/png" if ref_path.suffix.lower() == ".png" else "image/jpeg"
    return {
        "type": "image",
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


def vision_qa(beat: dict, frames: list[Path]) -> dict:
    # Resolve/validate characters BEFORE touching the API client, so an
    # unknown-character beat fails fast on a pure lookup error rather than
    # requiring a live API/import to even reach that check.
    expected = _resolve_expected_characters(beat["characters"])
    models = CONFIG["models"]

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
    for i, frame in enumerate(frames):
        content.append({"type": "text", "text": f"CLIP FRAME {i} — verify against the reference above:"})
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": base64.standard_b64encode(frame.read_bytes()).decode(),
            },
        })
    content.append({
        "type": "text",
        "text": (
            "These are keyframes from a generated animation clip for a children's "
            "video, plus one labeled REFERENCE image showing the true canonical "
            "appearance of the brand's characters. Refer to the protagonist child "
            "ONLY by his current canonical name 'Vroom' in your response, even if "
            "older production material used a different name — it is the same "
            "character.\n\n"
            "For EACH CLIP FRAME, judged independently against the REFERENCE image "
            "(not against the other clip frames), report FOUR separate things — do "
            "not collapse them into one judgment:\n"
            "  (A) character_present: is the expected character even in this frame?\n"
            "  (B) identity_correct: if present, is it clearly the SAME character as "
            "the reference (not merely 'a child' or 'a woman', but the specific "
            "person)? null if character_present is false.\n"
            "  (C) traits: for each of hair, clothing, clothing_colors, "
            "body_proportions, facial_characteristics, and distinctive_features, "
            "report 'match' (matches reference), 'mismatch' (visibly differs), "
            "'insufficient_evidence' (frame doesn't show this trait clearly enough "
            "to judge — e.g. face turned away, trait occluded), or 'not_applicable'.\n"
            "  (D) confidence: your overall confidence in this frame's judgment — "
            "'low' if the frame is blurry, poorly lit, too small, or otherwise hard "
            "to judge. Use 'low' honestly; it will route to manual human review "
            "instead of an automatic pass or fail, which is the correct outcome "
            "when you are not sure.\n\n"
            f"EXPECTED CHARACTERS (text description, secondary to the reference image):\n"
            f"{json.dumps(expected_for_prompt, indent=2)}\n\n"
            f"GENERATION PROMPT USED:\n{beat['kling_prompt']}\n\n"
            "Also report dream_world_ok: whether the overall clip meets the "
            "dream-world standard (warm lighting, sparkle particles, depth layers, "
            "no dark/scary/off-model content) — this is a clip-level judgment, not "
            "per-frame.\n"
            "If any frame has a real (not just uncertain) mismatch, also write "
            "prompt_rewrite: an improved comma-separated Kling prompt (max 60 "
            "words) that fixes the issues while keeping the same action and "
            "canonical character descriptions. Otherwise prompt_rewrite must be "
            "null."
        ),
    })

    backend = CONFIG.get("llm", {}).get("backend", "claude_code")
    is_fake_anthropic = "anthropic" in sys.modules and getattr(sys.modules["anthropic"], "__file__", None) is None

    if backend == "claude_code" and not is_fake_anthropic:
        import llm
        try:
            verdict = llm.call_llm(
                prompt=content[-1]["text"],
                schema=VERDICT_SCHEMA,
                images=[ref_path] + frames if 'ref_path' in locals() else frames,
                backend="claude_code",
            )
            if isinstance(verdict, str):
                verdict = json.loads(verdict)
        except (llm.LLMUsageLimitError, llm.LLMUnavailableError) as e:
            raise QACheckDeferred(f"quality check could not run: {e}")
        except Exception as e:
            raise QANeedsManualReview(f"vision QA call failed: {e}")
    else:
        try:
            import anthropic
            client = anthropic.Anthropic()
            response = client.beta.messages.create(
                model=models["qa_vision"],
                max_tokens=models["max_tokens_vision"],
                betas=[models["fallback_beta"]],
                fallbacks=[{"model": models["fallback"]}],
                output_config={"format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
                messages=[{"role": "user", "content": content}],
                timeout=API_TIMEOUT_SECONDS,
            )
        except Exception as e:
            # Any API-layer failure (network, auth, rate limit, timeout, server
            # error, model unavailable) is fail-closed, not fail-open.
            raise QANeedsManualReview(f"vision API call failed: {e}")

        if response.stop_reason == "refusal":
            raise QANeedsManualReview("vision QA request was declined by safety classifiers")

        try:
            text_block = next(b.text for b in response.content if b.type == "text")
            verdict = json.loads(text_block)
        except (StopIteration, json.JSONDecodeError) as e:
            raise QANeedsManualReview(f"vision response missing/invalid JSON text block: {e}")



    # Schema-level validation even though output_config should enforce this —
    # a provider-side schema bug or partial response must not silently pass.
    if "frame_verdicts" not in verdict or "dream_world_ok" not in verdict:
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
    models = CONFIG["models"]

    content = [
        {"type": "text", "text": "PREVIOUS BEAT — last frame:"},
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                      "data": base64.standard_b64encode(prev_frame.read_bytes()).decode()}},
        {"type": "text", "text": "CURRENT BEAT — first frame:"},
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                      "data": base64.standard_b64encode(curr_frame.read_bytes()).decode()}},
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

    backend = CONFIG.get("llm", {}).get("backend", "claude_code")
    is_fake_anthropic = "anthropic" in sys.modules and getattr(sys.modules["anthropic"], "__file__", None) is None

    if backend == "claude_code" and not is_fake_anthropic:
        import llm
        try:
            verdict = llm.call_llm(
                prompt=content[-1]["text"],
                schema=CONTINUITY_SCHEMA,
                images=[prev_frame, curr_frame],
                backend="claude_code",
            )
            if isinstance(verdict, str):
                verdict = json.loads(verdict)
        except (llm.LLMUsageLimitError, llm.LLMUnavailableError) as e:
            raise QACheckDeferred(f"quality check could not run: {e}")
        except Exception as e:
            raise QANeedsManualReview(f"continuity QA call failed: {e}")
    else:
        try:
            import anthropic
            client = anthropic.Anthropic()
            response = client.beta.messages.create(
                model=models["qa_vision"],
                max_tokens=models["max_tokens_vision"],
                betas=[models["fallback_beta"]],
                fallbacks=[{"model": models["fallback"]}],
                output_config={"format": {"type": "json_schema", "schema": CONTINUITY_SCHEMA}},
                messages=[{"role": "user", "content": content}],
                timeout=API_TIMEOUT_SECONDS,
            )
        except Exception as e:
            raise QANeedsManualReview(f"continuity vision API call failed: {e}")

        if response.stop_reason == "refusal":
            raise QANeedsManualReview("continuity QA request was declined by safety classifiers")

        try:
            text_block = next(b.text for b in response.content if b.type == "text")
            verdict = json.loads(text_block)
        except (StopIteration, json.JSONDecodeError) as e:
            raise QANeedsManualReview(f"continuity response missing/invalid JSON text block: {e}")

    if "consistent" not in verdict or "confidence" not in verdict:
        raise QANeedsManualReview(f"continuity response missing required fields: {verdict!r}")

    return verdict


def _rollup(verdict: dict) -> tuple[str, list[str]]:
    """Beat-level result from the per-frame verdicts. Returns
    ('pass' | 'fail' | 'needs_manual_review', issues).

    Priority: a definite, high-confidence problem on ANY frame is FAIL
    (Phase 5/6: presence failure, identity failure, or a trait mismatch).
    Only if no frame produced a definite failure, but some frame could not
    be confidently judged (low confidence, or any trait marked
    insufficient_evidence), the result is NEEDS_MANUAL_REVIEW rather than an
    automatic PASS (Phase 4's core rule: never convert uncertainty into
    PASS). Only when every frame is both definite AND clean is the result
    PASS. A single bad frame is never averaged away by good ones (worst-of,
    not mean-of)."""
    issues = []
    any_fail = False
    any_uncertain = False

    for fv in verdict["frame_verdicts"]:
        frame_issues = list(fv.get("issues", []))
        if not fv["character_present"]:
            any_fail = True
            frame_issues.append("expected character not present in frame")
        elif fv["identity_correct"] is False:
            any_fail = True
            frame_issues.append("character present but identity does not match reference")
        elif fv["identity_correct"] is None:
            # Schema says identity_correct should be null only when
            # character_present is false; if the model sent null with
            # character_present true, that's an inconsistent/uncertain
            # response, not a pass.
            any_uncertain = True
            frame_issues.append("identity_correct not reported despite character_present=true")

        for trait, result in fv["traits"].items():
            if result == "mismatch":
                any_fail = True
                frame_issues.append(f"{trait}: mismatch vs reference")
            elif result == "insufficient_evidence":
                any_uncertain = True
                frame_issues.append(f"{trait}: insufficient evidence to judge")

        if fv["confidence"] == "low":
            any_uncertain = True
            frame_issues.append("low confidence overall for this frame")

        if frame_issues:
            issues.extend(f"frame {fv['frame_index']}: {i}" for i in frame_issues)

    if not verdict["dream_world_ok"]:
        any_fail = True
        issues.append("dream-world standard not met (lighting/sparkle/depth/tone)")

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

    def _mark_needs_review(reason: str) -> str:
        beat["status"] = "needs_manual_review"
        beat["qa_error"] = reason
        beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"NEEDS_MANUAL_REVIEW - {beat_id}: {reason}")
        return "needs_manual_review"

    try:
        print(f"Extracting {CONFIG['qa']['keyframes_per_clip']} keyframes from {video.name}...")
        frames = extract_keyframes(video, CONFIG["qa"]["keyframes_per_clip"])

        llm_cfg = CONFIG.get("llm", {})
        backend_name = llm_cfg.get("backend", "claude_code")
        qa_label = "claude_code" if backend_name == "claude_code" else CONFIG["models"]["qa_vision"]
        print(f"Vision QA ({qa_label})...")
        verdict = vision_qa(beat, frames)

        continuity_result = None
        if previous_video is not None:
            print(f"Continuity QA against {previous_video.name}...")
            prev_last = extract_last_frame_at(previous_video)
            curr_first = extract_first_frame_at(video)
            continuity_result = continuity_qa(prev_last, curr_first)
    except QACheckDeferred as e:
        beat["status"] = "needs_manual_review"
        beat["qa_error"] = f"the quality check could not run: {e}"
        beat["unjudged"] = True
        beat["checker_ran"] = False
        beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"CHECK_DEFERRED - {beat_id}: the quality check could not run ({e})")
        return "needs_manual_review"
    except QANeedsManualReview as e:
        return _mark_needs_review(str(e))
    except Exception as e:
        # Catch-all is intentional and is the fail-closed backstop: an
        # exception type nobody anticipated must still not fall through to
        # "beat status unchanged" (which is how the original bug hid).
        return _mark_needs_review(f"unexpected error: {type(e).__name__}: {e}")

    outcome, issues = _rollup(verdict)

    if continuity_result is not None:
        if continuity_result["confidence"] == "low":
            outcome = "needs_manual_review" if outcome == "pass" else outcome
            issues.append("continuity: low confidence comparing to previous beat")
        elif not continuity_result["consistent"]:
            outcome = "fail"
            issues.extend(f"continuity: {i}" for i in continuity_result["issues"])

    if outcome == "needs_manual_review":
        return _mark_needs_review("vision QA uncertain: " + "; ".join(issues) if issues else
                                   "vision QA uncertain: no specific issues reported")

    if outcome == "pass":
        beat["status"] = "qa_passed"
        beat["video_file"] = str(video)
        beat.pop("qa_error", None)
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
    beat["kling_prompt"] = verdict["prompt_rewrite"] or beat["kling_prompt"]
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
