"""
Stage 3: prompt QA. Every Muse prompt is checked before a single Muse
token is spent, so the video engine is asked only for shots it can make.

Video models fail in predictable ways. Each beat's prompt is checked for:
  code (no AI)   text or letters on screen, counting more than 5 things,
                 crowds, morphing/transforming, risky camera moves (errors);
                 fine hand work, several actions at once, ambiguous he/she/it
                 with 2+ characters, negations, an end pose that is still
                 moving, a long action (warnings for the critic)
  AI critic      scores visual clarity, identity safety, physical
                 plausibility, continuity with the previous shot and render
                 risk, 1-10; every score must be >= 8. It also sees the
                 failures Muse/QA actually produced before
                 (queue/approved qa_issues + muse_corrections_log.jsonl).

A failing beat gets a plainer visual rewrite of its action and end pose
(same story event; the script and its story review are untouched), the
prompts are rebuilt, and everything is checked again (3 rounds). If any
beat still fails, nothing goes to Muse. A pass is saved in prompt_qa.json
locked to the exact prompts; muse_bridge refuses to run without it.

  python pipeline/prompt_qa.py --episode ep007
"""

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import llm  # noqa: E402
import muse_capabilities  # noqa: E402
import prompt_learning  # noqa: E402
from story_lint import MAX_ACTION_SENTENCES, MAX_THEN  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
MIN_SCORE = 8
ROUNDS = 3
CRITERIA = {
    "visual_clarity": "One readable action a 3-year-old sees with the sound off; nothing implied.",
    "identity_safety": "Nothing that makes the model redraw a character (morphs, costume changes, "
                       "extreme close-ups of hands, heavy occlusion, characters overlapping).",
    "physical_plausibility": "The motion fits 10 seconds and simple physics; no tiny precise hand work.",
    "continuity": "Starts exactly where the previous shot ended; ends on a held, describable pose.",
    "render_risk": "10 = nothing a video model typically garbles (text, counts > 5, crowds, "
                   "fast camera, liquids splashing onto faces, mirrors/reflections).",
}

# code checks: (name, pattern, is_error, why)
RISKS = [
    ("text_on_screen", re.compile(
        r"\b(letters?|spell(s|ed|ing)?|sign (that )?(says|reads)|labell?ed|written|writes|"
        r"words? (appear|glow|float|light)|numbers? (appear|glow|float|light)|text)\b|"
        r"\b[A-Za-z](?:-[A-Za-z]){2,}\b|\"[^\"]{2,}\"", re.I), True,
     "video models garble text and letters; show the object instead"),
    ("counting", re.compile(
        r"\b(six|seven|eight|nine|ten|eleven|twelve|twenty|dozens?|hundreds?|[6-9]|\d{2,})\s+"
        r"(?!seconds?\b)[a-z]+", re.I), True,
     "models miscount more than 5 things; show 3 or fewer"),
    ("crowd", re.compile(r"\b(crowd|everyone|all of them|a group of|lots of people|many friends)\b", re.I),
     True, "crowds blur faces and break character identity"),
    ("morph", re.compile(r"\b(turns? into|transforms?( into)?|morphs?|becomes a|shape-?shifts?)\b", re.I),
     True, "transformations make the model redraw the character"),
    ("camera", re.compile(r"\b(360|whip[- ]pan|fly[- ]through|orbits? around|rapid cuts?|split[- ]screen|"
                          r"spins? around (the|them|him|her)|crash zoom)\b", re.I),
     True, "fast or complex camera moves break continuity"),
    ("fine_hands", re.compile(r"\b(ties?|tying|threads?|buttons?|typing|types|draws?|drawing|"
                              r"squeezes? (the )?toothpaste|pours? .{0,20} into|picks? up (a |the )?tiny)\b", re.I),
     False, "precise hand work often comes out mangled; keep hands simple or off-screen"),
    ("negation", re.compile(r"\b(not|never|without|doesn't|don't|isn't|won't|no longer)\b", re.I),
     False, "models ignore negations; say what to show"),
    ("puff_from_blanket", re.compile(
        r"\b(puff|smoke|cloud|gas|fart)s?\b[^.!?\n]{0,60}\b(blanket|bedding|sheet|groin|bottom|body|rear)\b|"
        r"\b(blanket|bedding|sheet)\b[^.!?\n]{0,60}\b(puff|smoke|cloud|gas)\b", re.I), True,
     "puffs or smoke must emerge strictly from the character's open mouth (burp/yawn), never blankets, bedding, or body"),
    ("standing_sleep", re.compile(
        r"\b(stand(s|ing)?|on (his|her|their)?\s*feet)\b[^.!?\n]{0,60}\b(asleep|fall(s)? asleep|sleeping)\b|"
        r"\b(asleep|sleeping)\b[^.!?\n]{0,60}\b(stand(s|ing)?|on (his|her|their)?\s*feet)\b", re.I), True,
     "characters cannot sleep while standing; they must lie down in bed"),
    ("holding_toothbrush_sleep", re.compile(
        r"\b(asleep|sleeping)\b[^.!?\n]{0,60}\b(holding|with)\b[^.!?\n]{0,30}\b(toothbrush|brush)\b|"
        r"\b(holding|with)\b[^.!?\n]{0,30}\b(toothbrush|brush)\b[^.!?\n]{0,60}\b(asleep|sleeping)\b", re.I), True,
     "characters cannot hold a toothbrush while asleep; toothbrushes must be put away"),
    ("cross_brushing", re.compile(
        r"\bbrushes?\s+(?!their\b|his\b|her\b)[A-Za-z]+'s\s+teeth\b", re.I), True,
     "each character must hold and brush their own teeth; no cross-brushing"),
]
PRONOUNS = re.compile(r"\b(he|she|him|her|his|it|its)\b", re.I)
MOVING_END = re.compile(r"\b(runs?|running|jumps?|jumping|flies|flying|spinning|falling|chasing|rolling)\b", re.I)
MAX_ACTION_WORDS = 35


class PromptQAFailed(Exception):
    pass


def _lines(prompt: str) -> dict:
    out = {}
    for line in prompt.splitlines():
        m = re.match(r"(ACTION[^:]*|END ON):\s*(.*)", line)
        if m:
            out["END ON" if m.group(1) == "END ON" else "ACTION"] = m.group(2)
    return out


# Moves, not framings (close-up, wide, medium are where the camera sits).
CAMERA_MOVES = re.compile(r"\b(push(es|ing)?[- ]?in|pull(s|ing)?[- ]?back|pans?|panning|tilt(s|ing)?|zoom(s|ing)?|"
                          r"track(s|ing)?|dolly|crane|glid(e|es|ing)|follow(s|ing)?|snaps?|orbit(s|ing)?|"
                          r"whip|swoop(s|ing)?)\b", re.I)
SCREEN_TEXT = re.compile(r"\b(reading|reads|says|saying|spelling|with)\s+[\"']?[A-Z]{2,}\b"
                         r"|\b(banner|sign|label|poster)s?\b[^.,;]*\b(reading|says|saying)\b")


def _camera_and_place(beat: dict) -> tuple[str, str]:
    parts = _lines(beat.get("prompt") or "")
    action_line = parts.get("ACTION (one continuous shot, no cuts)", "")
    camera = beat.get("camera") or (action_line.split("Camera:", 1)[1].strip() if "Camera:" in action_line else "")
    return camera, beat.get("location") or ""


def code_check(beat: dict) -> tuple[list[str], list[str]]:
    """(errors, warnings) for one beat's prompt."""
    parts = _lines(beat.get("prompt") or "")
    action = beat.get("action") or parts.get("ACTION", "")
    end = beat.get("end_state") or parts.get("END ON", "")
    shown = f"{action} {end}"
    errors, warnings = [], []
    for name, pat, is_error, why in RISKS:
        m = pat.search(shown)
        if m:
            (errors if is_error else warnings).append(f"{name} ({m.group(0)!r}): {why}")
    for hard in muse_capabilities.matches(shown):  # what Muse itself said it renders badly
        errors.append(f"muse_hard ({hard['phrase']!r}): Muse renders this badly: {hard['what']}"
                      + (f"; instead: {hard['instead']}" if hard.get("instead") else ""))
    camera, place = _camera_and_place(beat)
    moves = [m.group(0) for m in CAMERA_MOVES.finditer(camera)]
    if re.search(r"\bthen\b", camera, re.I) or len(moves) > 1:
        errors.append(f"camera ({camera[:60]!r}): one simple move per 10-second shot (a hold, a slow "
                      "push-in or a slow pan); chained moves break continuity")
    for where, text in (("camera", camera), ("location", place)):
        m = SCREEN_TEXT.search(text)
        if m:
            errors.append(f"text_on_screen in {where} ({m.group(0)!r}): models garble written words; "
                          "captions are added in the edit")
    if len(beat.get("characters") or []) >= 2 and PRONOUNS.search(action):
        warnings.append(f"pronoun ({PRONOUNS.search(action).group(0)!r}) with "
                        f"{len(beat['characters'])} characters: name who does what")
    if MOVING_END.search(end):
        warnings.append(f"end pose still moving ({MOVING_END.search(end).group(0)!r}): end on a held pose")
    risky = prompt_learning.risky_phrases()
    hit = sorted(w for w in prompt_learning._words(shown) if w in risky)
    if hit:
        warnings.append("failed on Muse before (" + ", ".join(f"{w} {risky[w]}x" for w in hit)
                        + "): word it differently")
    if len(action.split()) > MAX_ACTION_WORDS:
        warnings.append(f"action is {len(action.split())} words; keep it under {MAX_ACTION_WORDS}")
    if action.lower().count(" and ") + action.count(",") > 3:
        warnings.append("several actions at once; one action per shot")
    return errors, warnings


def fix_camera(script: dict) -> dict:
    """Mechanical fix for 'chained camera moves': keep the first move, drop the rest ('Slow pan following
    Viv around the bed' becomes 'Slow pan.'). No AI round-trip for a wording slip."""
    import copy
    out = copy.deepcopy(script)
    for sc in out.get("scenes") or []:
        camera = sc.get("camera") or ""
        moves = [m.group(0).lower() for m in CAMERA_MOVES.finditer(camera)]
        if not (re.search(r"\bthen\b", camera, re.I) or len(moves) > 1):
            continue
        first = re.sub(r"[- ]", "-", moves[0]) if moves else ""
        if first.startswith("push"):
            sc["camera"] = "Slow push-in."
        elif first.startswith("pull"):
            sc["camera"] = "Slow pull-back."
        elif first.startswith(("tilt",)):
            sc["camera"] = "Slow tilt."
        else:
            sc["camera"] = "Slow pan."
    return out


def script_render_errors(script: dict) -> list[str]:
    """The same render-risk code checks, run on the screenplay while the story
    can still change (story review), so a shot Muse can't render is simplified
    there instead of patched prompt by prompt later."""
    out = []
    for sc in script.get("scenes") or []:
        beat = {k: sc.get(k, "") for k in ("action", "end_state", "camera", "location")}
        beat["characters"] = sc.get("characters") or []
        out += [f"scene {sc.get('id')}: {e}" for e in code_check(beat)[0]]
    return out


def known_failures(limit: int = 15) -> list[str]:
    """What actually went wrong before: QA issues on earlier takes + Muse corrections."""
    seen = []
    approved = BASE / "queue" / "approved"
    for f in sorted(approved.glob("*.json")) if approved.exists() else []:
        try:
            seen += json.loads(f.read_text(encoding="utf-8-sig")).get("qa_issues") or []
        except (ValueError, OSError):
            pass
    log = BASE / "muse_corrections_log.jsonl"
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                seen.append(json.loads(line).get("correction", ""))
            except ValueError:
                pass
    uniq = list(dict.fromkeys(x for x in seen if x))
    return uniq[-limit:]


CRITIC_SCHEMA = {
    "type": "object",
    "properties": {"beats": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "beat_id": {"type": "string"},
            **{k: {"type": "integer", "minimum": 1, "maximum": 10} for k in CRITERIA},
            "problems": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
            "rewrite_action": {"type": "string", "description": "plainer visual action, same story event; '' if fine"},
            "rewrite_end_state": {"type": "string", "description": "held end pose; '' if fine"},
            "rewrite_camera": {"type": "string", "description": "one simple camera move; '' if fine"},
            "rewrite_transition": {"type": "string",
                                   "description": "how this shot starts, matching the previous END ON; '' if fine"},
            "rewrite_location": {"type": "string",
                                 "description": "the set described without written words; '' if fine"},
        },
        "required": ["beat_id", *CRITERIA, "problems", "rewrite_action", "rewrite_end_state",
                     "rewrite_camera", "rewrite_location", "rewrite_transition"],
        "additionalProperties": False}}},
    "required": ["beats"], "additionalProperties": False,
}


def critic(beats: list[dict], checks: dict, ask=llm.claude_code_json, last: dict | None = None) -> dict:
    """`last`: this critic's verdicts on the previous round, so a rewrite is
    judged on whether it fixed them (the same memory the story editor has)."""
    last = last or {}
    rubric = "\n".join(f"- {k}: {v}" for k, v in CRITERIA.items())
    fails = known_failures()
    listing = "\n\n".join(
        f"=== {b['beat_id']} ({', '.join(b.get('characters') or [])})\n{b['prompt']}\n"
        f"code errors (must be rewritten): {'; '.join(checks[b['beat_id']][0]) or 'none'}\n"
        f"code warnings: {'; '.join(checks[b['beat_id']][1]) or 'none'}"
        + (f"\nyour notes last round (scores {_short(last[b['beat_id']])}): "
           + ("; ".join(last[b['beat_id']].get("problems") or []) or "none")
           if b["beat_id"] in last else "") for b in beats)
    prompt = (
        "You are the shot supervisor for Blobby World, sending prompts to an AI video engine "
        "(Muse, ~10 s per clip, continuing each shot from the previous one's last frame). Judge "
        "each prompt only on whether the engine will render it cleanly and on-model; the story "
        "is already approved. Score 1-10 per criterion (8 = safe to generate).\n"
        "CALIBRATION STANDARD: A score of 8-10 means safe to generate in 3D cartoon style. "
        "Standard cartoon elements (whimsical floating beds, kawaii pastel jelly blobbies, magical sparkle puffs, toothbrush dance, cartoon snore bubbles) are fully supported and encouraged. "
        "Only dock below 8 if there is an actual catastrophic render risk: text/letters on screen, morphing/body gore, crowd > 5 characters, or wild 360 camera spins.\n"
        "Be brief (code reads it): for a shot that passes, problems [] and every rewrite ''; "
        "otherwise at most 3 problems of 12 words or fewer.\n"
        f"{rubric}\n\nMANDATORY REQUIREMENT: For ANY beat that receives a score under 8 on ANY criterion, you MUST provide non-empty string values for 'rewrite_action', 'rewrite_end_state' and 'rewrite_transition' that fix the problem. Never leave rewrites empty on a failing beat.\nFor any beat under 8 anywhere, or with code errors, give rewrite_action and rewrite_end_state: "
        "the SAME story event in plainer visual terms the engine renders reliably (simple big "
        "motions, named characters, no on-screen text, 3 or fewer objects, a held end pose). "
        "The shots are one chain: each starts from the previous shot's END ON. When you change "
        "an end pose, rewrite the next shot so it starts from the new one; keep props where the "
        "previous shot left them. Judge a rewritten shot on whether it fixed your notes from last "
        "round; don't trade one problem for a new one.\n"
        "If the shot's TRANSITION or start no longer matches its action or the previous END ON, "
        "give rewrite_transition. Rewrite a failing shot as a whole (transition, action, camera, "
        "end pose together) so its parts agree.\n"
        "If the camera chains moves, give rewrite_camera: ONE simple move (a hold, a slow push-in "
        "or a slow pan). If the set has written words (a banner or label reading X), give "
        "rewrite_location without them, otherwise the same place. "
        f"Keep the same characters. At most {MAX_ACTION_SENTENCES} short sentences and at most "
        f"{MAX_THEN} 'then' (a longer rewrite breaks the story gate and is thrown away).\n"
        + (("\nThese went wrong on earlier generations; avoid them:\n- " + "\n- ".join(fails) + "\n")
           if fails else "")
        + (("\n" + muse_capabilities.text_block() + "\n") if muse_capabilities.text_block() else "")
        + (("\n" + prompt_learning.lessons_block() + "\n") if prompt_learning.lessons_block() else "")
        + f"\nPROMPTS:\n{listing}")
    s = CONFIG.get("llm") or {}
    try:
        out = ask(prompt, CRITIC_SCHEMA, model=s.get("model"), timeout=int(s.get("timeout_seconds", 900)))
    except llm.LLMUnavailable as e:
        raise PromptQAFailed(f"prompt critic could not run ({e}); prompts not passed")
    return {b["beat_id"]: b for b in out["beats"]}


def _short(verdict: dict) -> str:
    return ", ".join(f"{k} {verdict.get(k)}" for k in CRITERIA)


def critic_mode() -> str:
    """'errors_only' (default): the code checks decide and the model critic only repairs shots with a code
    error. 'gate': the critic's scores must also reach MIN_SCORE (the old behaviour). Calibration
    (pipeline/calibration/): on ep001 the critic would have failed 10 of 10 shots Muse rendered and
    approved; on ep007 neither critic version predicted which shots needed many takes. It cost ~110 s a run
    and rewrite rounds that churned; the reviews that see pixels (clip QA, episode review) are the real gate."""
    return (CONFIG.get("qa") or {}).get("prompt_critic_mode", "errors_only")


def prompts_sha(beats: list[dict]) -> str:
    pairs = [[b["beat_id"], b.get("planned_prompt") or b.get("prompt") or b.get("kling_prompt")]
             for b in sorted(beats, key=lambda b: b["beat_id"])]
    return hashlib.sha256(json.dumps(pairs, ensure_ascii=False).encode("utf-8")).hexdigest()


def _undo_rule_breaks(visual: dict, beats: list[dict], before: dict) -> dict:
    """Undo, shot by shot, rewrites that break story_lint; {beat_id: [errors]}."""
    from story_lint import lint
    by_scene = {f"scene {sc.get('id')}": (b["beat_id"], sc) for b, sc in zip(beats, visual["scenes"])}
    rejected = {}
    for err in lint(visual, CONFIG.get("muse"))["errors"]:
        sid = err.split(":", 1)[0]
        if sid in by_scene and by_scene[sid][0] in before:
            bid, sc = by_scene[sid]
            sc.update(before[bid])
            rejected.setdefault(bid, []).append(err.split(":", 1)[1].strip())
    return rejected


def run(episode: str, episodes_dir: Path | None = None, ask=llm.claude_code_json) -> dict:
    """Check, rewrite and re-check the episode's prompts; write beats.json and
    prompt_qa.json. Raises PromptQAFailed if any beat is still unsafe."""
    import timeline_parser
    ep_dir = Path(episodes_dir or BASE / "episodes") / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    visual = copy.deepcopy(script)  # Muse wording only; the approved script stays as is
    beats = json.loads((ep_dir / "beats.json").read_text(encoding="utf-8-sig"))
    report, rejected, verdicts_before = {}, {}, {}
    gate_mode = critic_mode() == "gate"
    for rnd in range(1, ROUNDS + 1):
        checks = {b["beat_id"]: code_check(b) for b in beats}
        told = {bid: (errs, w + [f"your last rewrite was thrown away ({m}); keep any new one shorter"
                                 for m in rejected.get(bid, [])])
                for bid, (errs, w) in checks.items()}  # the critic hears why; pass/fail doesn't change
        if gate_mode:
            verdicts = critic(beats, told, ask, last=verdicts_before)
        else:  # code checks decide; the model is only asked to repair shots that have a code error
            broken = [b for b in beats if checks[b["beat_id"]][0]]
            verdicts = critic(broken, {b["beat_id"]: told[b["beat_id"]] for b in broken}, ask,
                              last=verdicts_before) if broken else {}
        merged_verdicts = {**verdicts_before, **verdicts}
        verdicts_before = merged_verdicts
        report, before = {}, {}
        changed = False
        for b, sc in zip(beats, visual["scenes"]):
            v = merged_verdicts.get(b["beat_id"]) or {}
            errors, warnings = checks[b["beat_id"]]
            scores = {k: v.get(k, 0) for k in CRITERIA} if v else {}
            ok = not errors and (not gate_mode or min(scores.values(), default=0) >= MIN_SCORE)
            report[b["beat_id"]] = {"pass": ok, "scores": scores, "code_errors": errors,
                                    "code_warnings": warnings, "critic_problems": v.get("problems", [])}
            fields = {"action": v.get("rewrite_action"), "end_state": v.get("rewrite_end_state"),
                      "camera": v.get("rewrite_camera"), "location": v.get("rewrite_location"),
                      "transition": v.get("rewrite_transition")}
            if not ok and rnd < ROUNDS and any(fields.values()):
                before[b["beat_id"]] = {k: sc.get(k, "") for k in fields}
                sc.setdefault("story_action", sc["action"])
                for k, val in fields.items():
                    if val:
                        if k == "transition" and sc.get("transition", "").lower().startswith("cut to") and not val.lower().startswith("cut"):
                            continue
                        sc[k] = val
                changed = True
        if all(r["pass"] for r in report.values()) or not changed:
            break
        # A rewrite that breaks a flow rule (3 sentences in one shot...) is
        # undone for that shot only; the others keep their fixes.
        rejected = _undo_rule_breaks(visual, beats, before)
        if rejected:
            print(f"  prompt QA round {rnd}: undid {len(rejected)} rewrite(s) that broke the flow rules")
        try:
            beats = timeline_parser.build_beats(episode, visual)
        except timeline_parser.StoryGateFailed as e:
            raise PromptQAFailed(f"visual rewrites broke the flow rules: {e}")
        print(f"  prompt QA round {rnd}: rewrote {sum(not r['pass'] for r in report.values())} prompt(s)")
    passed = all(r["pass"] for r in report.values())
    for b in beats:
        b["prompt_qa"] = report.get(b["beat_id"])
    (ep_dir / "beats.json").write_text(json.dumps(beats, indent=2, ensure_ascii=False), encoding="utf-8")
    result = {"verdict": "pass" if passed else "fail", "prompts_sha": prompts_sha(beats), "beats": report,
              "fallback_calls": llm.fallback_calls()}
    (ep_dir / "prompt_qa.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    if not passed:
        bad = [f"{bid}: " + "; ".join(r["code_errors"] + r["critic_problems"])[:200]
               for bid, r in report.items() if not r["pass"]]
        raise PromptQAFailed("prompts not safe to generate:\n  - " + "\n  - ".join(bad))
    return result


def require_passed(ep_dir: Path, beats: list[dict]) -> None:
    """Muse runs only on prompts that passed prompt QA, unchanged since."""
    f = Path(ep_dir) / "prompt_qa.json"
    if not f.exists():
        raise PromptQAFailed(f"{Path(ep_dir).name}: prompts were never checked (prompt_qa.py)")
    qa = json.loads(f.read_text(encoding="utf-8"))
    if qa.get("verdict") != "pass":
        raise PromptQAFailed(f"{Path(ep_dir).name}: prompt QA did not pass")
    if qa.get("prompts_sha") != prompts_sha(beats):
        raise PromptQAFailed(f"{Path(ep_dir).name}: prompts changed after prompt QA; check them again")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    try:
        result = run(args.episode)
    except PromptQAFailed as e:
        print(f"STOPPED: {e}")
        sys.exit(1)
    print(f"Prompt QA passed for {len(result['beats'])} prompts")


if __name__ == "__main__":
    main()
