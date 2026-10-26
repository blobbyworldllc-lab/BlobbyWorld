"""
AI story review — the judgement the rule-based story gate (story_lint.py)
can't make: is the hook gripping, can a 3-year-old follow it with the sound
off, does every scene cause the next, is it funny often enough, do the
characters act like themselves, does the ending pay off?

Runs on the Claude subscription via Claude Code (llm.py), after story_lint
passes and before any prompt is built or Muse token spent. A script below the
bar is rewritten by the Creative Director with the reviewer's notes, up to
`story_review.max_revisions` times.

Fails closed: if the reviewer can't run, the script is NOT treated as passed.

Usage:
  python pipeline/story_review.py --episode ep007            # review only
  python pipeline/story_review.py --episode ep007 --revise   # review + rewrite loop
"""

import argparse
import json
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import llm  # noqa: E402
from analytics import learnings_text  # noqa: E402
from story_lint import MAX_CHARACTERS, MAX_DIALOGUE_WORDS, MAX_HOOK_DIALOGUE_WORDS, lint  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))

CRITERIA = {
    "hook": "Something surprising and moving on screen in the first 3 seconds that makes a "
            "toddler stop scrolling; not a slow intro.",
    "clarity": "A 3-year-old can follow who wants what and what is happening with the sound "
               "off; one clear action per shot; no confusing jumps.",
    "logic": "Every scene is caused by the one before; problem, attempts and solution make "
             "sense; nothing happens for no reason.",
    "comedy": "A visual gag or surprise at least every 15-20 seconds, physical and "
              "toddler-readable (slapstick, silly reactions), joyful faces.",
    "characters": "Each character acts like themselves: Viv curious and mischievous, Mom "
                  "warm and inviting, Flamewelp's fire playful and harmless, Astrid blows "
                  "bubbles, Turbo and Bolt are robot vacuums; nobody is off-model in behaviour.",
    "stakes": "A clear goal and obstacle; at least one attempt or setback before the solution, "
              "so the win feels earned.",
    "payoff": "The ending is satisfying, celebratory and rewatchable; the lesson is shown, "
              "not lectured.",
    "freshness": "No repeated or filler shots; each 10-second shot shows something new.",
    "song_sync": "The song is catchy and simple to sing along to, and every song scene shows "
                 "what its lyrics say (sing 'jump' -> they jump), so the words and the "
                 "pictures teach the same thing.",
    "real_world_logic": "Everyday logic holds, as a parent would check it: teeth are brushed at "
                        "the bathroom sink (scenes go to the bathroom, then back); everyone brushes "
                        "with their OWN brush and nobody brushes another's teeth unless the "
                        "lesson is helping; going to sleep means lying in bed with the brush put "
                        "away; nobody stands, dances or holds props while 'asleep'; what a "
                        "character holds, wears and where they are never changes without a shot "
                        "that shows it; gas, smoke or green puffs are not a body-noise joke.",
    "filmable": "Each scene is one simple action an AI video engine renders cleanly in 10 "
                "seconds: one main mover, no prop hand-offs or throws, nobody entering and "
                "leaving in the same shot, no tiny hand work or mouth close-ups, no written "
                "words, the transition and start agree with the previous scene's end_state, "
                "and a held end pose.",
}

# The same criteria judged on the one-page plan. An outline has no shots,
# camera or dialogue yet, and its "because" lines are the writer's
# cause-and-effect notes, not something on screen; repeating a running gag is
# intended, so freshness asks whether it grows each time.
OUTLINE_CRITERIA = {
    "hook": "Beat 1 is a surprising, moving picture that makes a toddler stop scrolling; "
            "not a slow intro.",
    "clarity": "Each beat is ONE picture a 3-year-old can follow with the sound off; who wants "
               "what is obvious.",
    "logic": "Each beat is caused by an earlier one; every prop, character and fact is shown "
             "on screen in an earlier beat before it matters (a cause stated only in 'because' "
             "and never shown counts against this).",
    "comedy": "A physical, toddler-readable gag or surprise at least every second beat.",
    "characters": CRITERIA["characters"],
    "stakes": "The goal and what goes wrong without it are visible early; at least one attempt "
              "or setback before the solution, so the win feels earned.",
    "payoff": "The ending pays off the setups and running gags; satisfying and celebratory; the "
              "lesson is shown, not lectured.",
    "freshness": "No two beats show the same thing; each running gag escalates or changes each "
                 "time it returns (repeating it unchanged counts against this).",
    "song_sync": "The song beats act out the song_hook lines in order (sing 'up' -> brush up), "
                 "and the song helps the story, not a pause in it.",
    "real_world_logic": "Everyday logic holds, as a parent would check it: teeth are brushed at "
                        "the bathroom sink (beats go to the bathroom, then back); everyone brushes "
                        "with their OWN brush and nobody brushes another's teeth unless the "
                        "lesson is helping; going to sleep means lying in bed with the brush put "
                        "away; nobody stands, dances or holds props while 'asleep'; what a "
                        "character holds, wears and where they are never changes without a shot "
                        "that shows it; gas, smoke or green puffs are not a body-noise joke.",
    "filmable": "Each beat is one big, simple picture an AI video engine renders cleanly: one "
                "main mover, no prop hand-offs or throws, no tiny hand work or mouth close-ups, "
                "no written words.",
}
assert set(OUTLINE_CRITERIA) == set(CRITERIA)


def criteria(kind: str = "script") -> dict:
    return OUTLINE_CRITERIA if kind == "outline" else CRITERIA


# Short answers are fast answers: a review's time is mostly the notes it
# writes back (sonnet was no faster than the default model on the same
# ep007 screenplay: 31 s vs 35 s), so notes are capped in the prompt and schema.
MAX_SCENE_NOTES = 5
MAX_NOTE_WORDS = 25

import laughs  # noqa: E402
from laughs import LAUGH_MAP_SCHEMA  # noqa: E402

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "object",
            "properties": {k: {"type": "integer", "minimum": 1, "maximum": 10} for k in CRITERIA},
            "required": list(CRITERIA),
            "additionalProperties": False,
        },
        "scene_notes": {
            "type": "array",
            "maxItems": MAX_SCENE_NOTES,
            "items": {
                "type": "object",
                "properties": {
                    "scene_id": {"type": "integer"},
                    "problem": {"type": "string"},
                    "fix": {"type": "string"},
                },
                "required": ["scene_id", "problem", "fix"],
                "additionalProperties": False,
            },
        },
        "overall_notes": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
        "strongest_moment": {"type": "string"},
        "laugh_map": LAUGH_MAP_SCHEMA,
    },
    "required": ["scores", "scene_notes", "overall_notes", "strongest_moment"],
    "additionalProperties": False,
}


class ReviewUnavailable(Exception):
    """The reviewer could not run; the script is NOT passed."""


def _settings() -> dict:
    return {"min_score": 7, "max_revisions": 3, "judges": 1, "chatgpt_judge": False,
            **(CONFIG.get("story_review") or {})}


OUTLINE_NOTE = (
    "This is the STORY OUTLINE (the plan, one line per 10-second beat), written before any "
    "screenplay. Judge the story itself: is it gripping, simple, logical, funny, earned? "
    "Shot detail, dialogue and camera come later; don't mark them down for being absent. "
    "scene_notes use the beat number as scene_id.\n\n")


def _previous_block(previous: dict | None) -> str:
    """The editor's own notes on the last version, so a rewrite is judged on
    whether it fixed them, and fixed notes aren't reversed."""
    if not previous:
        return ""
    notes = list(previous.get("overall_notes") or []) + [
        f"scene {n['scene_id']}: {n['problem']} -> {n['fix']}" for n in previous.get("scene_notes") or []]
    if not notes:
        return ""
    return ("YOUR NOTES ON THE PREVIOUS VERSION (scores then: "
            + ", ".join(f"{k} {v}" for k, v in (previous.get("scores") or {}).items()) + "):\n- "
            + "\n- ".join(notes)
            + "\nThis is the rewrite. Check honestly whether each note is fixed. Don't "
            "ask to undo a fix you asked for (cut X, then add X back) unless you say why it "
            "was wrong. New notes only for real new problems.\n\n")


# The rules the code enforces (story_lint, outline_lint, outline.follows).
# The editor must know them: on Episode 7 it asked four rounds running for a
# sung line on the solution scene and a 4th character in the last shot, the
# code threw out every rewrite that did it, and song_sync never moved.
SCRIPT_RULES = (
    "RULES THE CODE ENFORCES (a rewrite that breaks one is thrown away, so never ask for a fix "
    "that breaks one; if the best fix would, give the best fix that keeps them, and don't mark "
    "the script down for following them):\n"
    "- Scene count, order, each scene's purpose and its outline characters are fixed by the "
    "approved outline; a scene may add characters only up to the limit.\n"
    f"- At most {MAX_CHARACTERS} characters on screen per scene (the Blobbies count as one).\n"
    "- Only scenes with purpose 'song' carry lyrics; they are consecutive and together are exactly "
    "song.lyrics; every other scene has lyrics [] (its lines are spoken, not sung).\n"
    f"- Scene 1 opens mid-action; at most {MAX_HOOK_DIALOGUE_WORDS} words of dialogue in scene 1 "
    f"and {MAX_DIALOGUE_WORDS} in any other.\n"
    "- One action per 10-second shot; no villains or schemes; bible characters only.\n\n")
OUTLINE_RULES = (
    "RULES THE CODE ENFORCES (a rewrite that breaks one is thrown away, so never ask for a fix "
    "that breaks one): 10-13 beats in arc order (hook first, celebration last, problem and "
    "solution present, an attempt or setback between); at most 3 characters per beat (the Blobbies "
    "count as one); each beat one action, 22 words or fewer, at most 2 commas, no 'then'; at most "
    "3 running gags; bible characters only; no villains.\n\n")


def build_prompt(script: dict, kind: str = "script", previous: dict | None = None) -> str:
    cast = "\n".join(f"- {e['name']}: {e.get('role', '')}"
                     + (f" ({e['locks']['age']})" if (e.get("locks") or {}).get("age") else "")
                     + (f"; {e['personality']}" if e.get("personality") else "")
                     for e in canon.BIBLE["characters"].values())
    rubric = "\n".join(f"- {k}: {v}" for k, v in criteria(kind).items())
    return (
        "You are the head story editor for Blobby World, a YouTube channel for children "
        "aged 2-6 aiming for episodes good enough to reach a million views. Review this "
        f"episode {'outline' if kind == 'outline' else 'script'} as a tough, specific editor.\n\n"
        + (OUTLINE_NOTE if kind == "outline" else "")
        + f"CAST:\n{cast}\n\n"
        + (OUTLINE_RULES if kind == "outline" else SCRIPT_RULES)
        + "Score each criterion 1-10 (7 = good enough to ship, 9+ = hit quality). Be honest; "
        "a generous score lets a weak episode spend production time.\n"
        f"{rubric}\n\n"
        f"Be brief (it is read by code): scene_notes only for scenes that drag a score below "
        f"{_settings()['min_score']}, at most {MAX_SCENE_NOTES}, each problem and fix in "
        f"{MAX_NOTE_WORDS} words or fewer (what to show instead; one action of about 10 seconds). "
        f"overall_notes: at most 3, {MAX_NOTE_WORDS} words each. strongest_moment: one short line, "
        "so a rewrite keeps it. " + (laughs.ASK + " " if kind == "script" else "") + "Nothing else.\n"
        "Production notes (not script problems): cold_open_scene_id is played automatically "
        "as a 3-second teaser BEFORE scene 1 and the intro jingle; voices, music and captions "
        "are added in the edit; each shot continues from the previous shot's end_state.\n\n"
        + (f"{learnings}\nJudge the script against these real-viewer lessons too.\n\n"
           if (learnings := learnings_text()) else "")
        + _previous_block(previous)
        + f"SCRIPT:\n{json.dumps(script, ensure_ascii=False, separators=(',', ':'))}"
    )


class StoryNotPassed(Exception):
    """The script about to be produced is not the one the story editor passed."""


def script_sha(script: dict) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(script, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def editor_version() -> str:
    """Changes whenever the editor's rubric or rules change, so a re-run never
    resumes from notes the current editor wouldn't give."""
    import hashlib
    import inspect
    text = json.dumps([CRITERIA, OUTLINE_CRITERIA, SCRIPT_RULES, OUTLINE_RULES, OUTLINE_NOTE, REVIEW_SCHEMA,
                       laughs.ASK, inspect.getsource(laughs.rate)])  # the laugh rules count as part of the editor
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def saved_review(ep_dir: Path, script: dict) -> dict | None:
    """The saved story_ai_review.json if it is for this exact script and the
    current editor, else None."""
    f = Path(ep_dir) / "story_ai_review.json"
    if not f.exists():
        return None
    saved = json.loads(f.read_text(encoding="utf-8"))
    if (saved.get("script_sha") != script_sha(script) or saved.get("editor") != editor_version()
            or not isinstance(saved.get("scores"), dict)):
        return None
    return {k: v for k, v in saved.items() if k not in ("history", "script_sha", "editor")}


def save_review(ep_dir: Path, script: dict, review: dict, history: list) -> None:
    """Write story_ai_review.json, locked to this exact script."""
    saved = {**review, "history": history, "script_sha": script_sha(script), "editor": editor_version(),
             "fallback_calls": llm.fallback_calls()}
    saved["proof"] = review_proof(saved)
    (Path(ep_dir) / "story_ai_review.json").write_text(json.dumps(saved, indent=2, ensure_ascii=False),
                                                       encoding="utf-8")


def review_proof(saved: dict) -> str:
    """Seals the verdict, scores and script sha together. Re-pointing script_sha at a hand-edited script (ep007:
    the laptop agent rewrote master_script.json and swapped the sha in the review) breaks the seal, so the lock
    only opens for a review the pipeline itself wrote."""
    import hashlib
    body = {k: saved.get(k) for k in ("script_sha", "verdict", "scores", "editor", "history")}
    return hashlib.sha256(("blobby-story-review:" + json.dumps(body, sort_keys=True, ensure_ascii=False))
                          .encode("utf-8")).hexdigest()


def require_passed(ep_dir: Path) -> None:
    """Fail closed unless the story editor passed the current master_script.json.
    Called before Muse prompts are built and before any shot is generated, so
    a script that skipped the review, or was edited after it, never reaches Muse."""
    ep_dir = Path(ep_dir)
    review_file = ep_dir / "story_ai_review.json"
    if not review_file.exists():
        raise StoryNotPassed(f"{ep_dir.name}: no story review yet; run "
                             f"python pipeline/run_pipeline.py --episode {ep_dir.name} --skip-generate")
    review = json.loads(review_file.read_text(encoding="utf-8"))
    if review.get("verdict") != "pass":
        raise StoryNotPassed(f"{ep_dir.name}: the story editor has not passed this script "
                             f"(scores {review.get('scores')})")
    if review.get("proof") != review_proof(review):
        raise StoryNotPassed(f"{ep_dir.name}: story_ai_review.json was not written by the review (its seal does "
                             "not match); never edit it or the script by hand. Run "
                             f"python pipeline/run_pipeline.py --episode {ep_dir.name} --skip-generate")
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    if review.get("script_sha") != script_sha(script):
        raise StoryNotPassed(f"{ep_dir.name}: master_script.json changed after the story review "
                             "passed; review it again")


def _with_fix(fix_schema: dict | None) -> dict:
    if not fix_schema:
        return REVIEW_SCHEMA
    return {**REVIEW_SCHEMA, "properties": {**REVIEW_SCHEMA["properties"], "fixed": fix_schema}}


def _fix_ask(kind: str) -> str:
    what = ("the whole corrected outline" if kind == "outline" else
            "only the scenes you change (complete, same ids) plus any episode fields you change")
    return (f"\n\nIf any score is below {_settings()['min_score']}, don't stop at notes: also return "
            f"`fixed`, the final version you would pass ({what}). It keeps every rule above and "
            "the strongest moment. Leave `fixed` out when everything passes.")


def _one_review(prompt: str, ask, schema: dict | None = None) -> dict:
    settings = CONFIG.get("llm") or {}
    try:
        result = ask(prompt, schema or REVIEW_SCHEMA, model=settings.get("model"),
                     timeout=int(settings.get("timeout_seconds", 900)))
    except llm.LLMUnavailable as e:
        raise ReviewUnavailable(f"story review could not run: {e}")
    scores = result.get("scores") or {}
    missing = [k for k in CRITERIA if not isinstance(scores.get(k), int)]
    if missing:
        raise ReviewUnavailable(f"story review returned no score for: {', '.join(missing)}")
    return result


def _json_object(reply: str) -> dict:
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    return json.loads(reply[start:end + 1])


def chatgpt_review(prompt: str, session: str, ask=None) -> dict | None:
    """A second, independent editor: ChatGPT through the chatgpt-integration
    bridge. None when the bridge isn't running (the Claude panel still judges)."""
    import writers_room
    ask = ask or writers_room.ask_chatgpt
    msg = (prompt + "\n\nReply with ONLY one JSON object: {\"scores\": {"
           + ", ".join(f'"{k}": 1-10' for k in CRITERIA)
           + "}, \"scene_notes\": [{\"scene_id\", \"problem\", \"fix\"}], "
             "\"overall_notes\": [...], \"strongest_moment\": \"...\"}")
    try:
        result = _json_object(ask(msg, session))
    except (writers_room.BridgeUnavailable, ValueError) as e:
        print(f"  ChatGPT editor skipped ({e})")
        return None
    scores = result.get("scores") or {}
    if any(not isinstance(scores.get(k), int) for k in CRITERIA):
        print("  ChatGPT editor skipped (its reply had no score for every criterion)")
        return None
    return result


def review(script: dict, ask=llm.claude_code_json, kind: str = "script",
           previous: dict | None = None, judges: int | None = None, second=None,
           fix_schema: dict | None = None) -> dict:
    """Score the script/outline. With the real model, `story_review.judges`
    editors score it in parallel and each criterion's median counts, so one
    noisy reading can't pass or fail a story; when `chatgpt_judge` is on and
    the bridge is up, ChatGPT scores it too and a criterion passes only if
    both editors pass it. (Stand-in reviewers in tests run once.)"""
    real = ask is llm.claude_code_json
    n = judges or (int(_settings()["judges"]) if real else 1)
    prompt = build_prompt(script, kind, previous)
    schema = _with_fix(fix_schema)  # the editor writes the fix in the same call
    ask_prompt = prompt + (_fix_ask(kind) if fix_schema else "")
    if n > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=n) as pool:
            panel = list(pool.map(lambda _: _one_review(ask_prompt, ask, schema), range(n)))
    else:
        panel = [_one_review(ask_prompt, ask, schema)]
    # median_low: with an even panel the lower middle counts (fail closed)
    import statistics
    scores = {k: statistics.median_low([r["scores"][k] for r in panel]) for k in CRITERIA}
    total = sum(scores.values())
    result = min(panel, key=lambda r: abs(sum(r["scores"][k] for k in CRITERIA) - total))
    result = {**result, "scores": scores}
    if n > 1:
        result["panel"] = [r["scores"] for r in panel]
    if second is None and real and _settings()["chatgpt_judge"]:
        second = lambda p: chatgpt_review(p, f"blobby-judge-{script_sha(script)[:12]}")  # noqa: E731
    other = second(prompt) if second else None
    if other:
        result["chatgpt_scores"] = other["scores"]
        result["scores"] = {k: min(scores[k], other["scores"][k]) for k in CRITERIA}
        result["overall_notes"] = list(result.get("overall_notes") or []) + [
            f"(second editor) {x}" for x in other.get("overall_notes") or []]
        result["scene_notes"] = list(result.get("scene_notes") or []) + list(other.get("scene_notes") or [])
    floor = _settings()["min_score"]
    result["weak"] = [k for k in CRITERIA if result["scores"][k] < floor]
    if kind == "script":  # the laugh rating is counted by code from the editor's laugh_map
        rating = laughs.rate(result.get("laugh_map"), script)
        result["scores"] = {**result["scores"], "laughs": rating["score"]}
        result["laugh_rating"] = rating
        if rating["score"] < floor:
            result["weak"].append("laughs")
            result["overall_notes"] = list(result.get("overall_notes") or []) + [
                "Laughs: " + p for p in rating["problems"][:3]]
    result["verdict"] = "fail" if result["weak"] else "pass"
    return result


def revision_notes(result: dict) -> str:
    lines = [f"Scores below {_settings()['min_score']}: "
             + ", ".join(f"{k} {result['scores'][k]}/10" for k in result["weak"])]
    lines += [f"- {n}" for n in result.get("overall_notes", [])]
    lines += [f"- scene {n['scene_id']}: {n['problem']} -> {n['fix']}"
              for n in result.get("scene_notes", [])]
    if result.get("strongest_moment"):
        lines.append(f"Keep the strongest moment: {result['strongest_moment']}")
    return "\n".join(lines)


def _panel(result: dict) -> dict:
    """Each editor's own scores, kept in the history so their spread is visible."""
    return {k: result[k] for k in ("panel", "chatgpt_scores") if k in result}


def review_and_revise(episode: str, script: dict, revise=None, ask=llm.claude_code_json,
                      max_revisions: int | None = None, kind: str = "script",
                      check=None, autofix=None, first: dict | None = None,
                      fix_schema: dict | None = None, apply_fix=None) -> tuple[dict, dict, list]:
    """Review; while it fails and revisions remain, rewrite with the notes.
    A rewrite that breaks the flow rules (story_lint, or `check` for an
    outline) is rejected too. `first` is a saved review of this exact script
    (a re-run resumes from its notes instead of scoring it again).
    With `fix_schema` and `apply_fix`, a failing review also carries the
    editor's own corrected version, used as the rewrite (one call per round
    instead of a review plus a separate rewrite); `revise` then only runs when
    the editor gave no fix, and for flow-rule fixes.
    Returns (final_script, final_review, history)."""
    fix_args = {"fix_schema": fix_schema} if fix_schema and apply_fix else {}
    if max_revisions is None:
        max_revisions = int(_settings()["max_revisions"])
    if check is None:
        def check(candidate):
            return lint(candidate, CONFIG.get("muse"))
    result = first or review(script, ask=ask, kind=kind, **fix_args)
    history = [{"attempt": 0, "scores": result["scores"], "verdict": result["verdict"],
                "weak": result["weak"], **_panel(result)}]
    notes = revision_notes(result) if result["verdict"] == "fail" else ""
    revisions = 0
    while result["verdict"] == "fail" and revise is not None and revisions < max_revisions:
        revisions += 1
        print(f"  story review: fail ({', '.join(result['weak'])}); revision {revisions}...")
        if fix_args and result.get("fixed"):
            print("  the editor wrote the fix itself")
            candidate = apply_fix(script, result["fixed"])
        else:
            candidate = revise(episode, script, notes)
        flow = check(candidate)
        if flow["errors"] and autofix:  # mechanical slips: fixed in code first
            candidate = autofix(candidate)
            flow = check(candidate)
        if flow["errors"]:
            # Usually small (a 3-sentence shot, a missing exit): fix just those on
            # the rewrite instead of throwing its story improvements away.
            print(f"  rewrite broke {len(flow['errors'])} flow rules; fixing them in the rewrite")
            fix = ("Fix ONLY these flow errors from the story gate; keep every other change:\n- "
                   + "\n- ".join(flow["errors"][:8]))
            candidate = revise(episode, candidate, fix)
            flow = check(candidate)
            if flow["errors"] and autofix:
                candidate = autofix(candidate)
                flow = check(candidate)
        if flow["errors"]:
            # Rewrite broke the flow rules: send it straight back with those
            # added; no point re-reviewing a script that can't be produced.
            history.append({"attempt": revisions, "rewrite_rejected": flow["errors"][:8]})
            print(f"  rewrite broke {len(flow['errors'])} flow rules; sending back")
            notes = (revision_notes(result) + "\nYour last rewrite broke these flow rules; "
                     "fix them too:\n- " + "\n- ".join(flow["errors"][:8]))
            # The editor's own fix was just rejected: never reuse it (ep007 looped on the same
            # rejected fix three times, scores unchanged); the next round writes with these notes.
            result = {**result, "fixed": None}
            continue
        script = candidate
        result = review(script, ask=ask, kind=kind, previous=result, **fix_args)
        history.append({"attempt": revisions, "scores": result["scores"],
                        "verdict": result["verdict"], "weak": result["weak"], **_panel(result)})
        notes = revision_notes(result) if result["verdict"] == "fail" else ""
    return script, result, history


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--revise", action="store_true",
                    help="rewrite with the Creative Director until it passes")
    args = ap.parse_args()
    ep_dir = BASE / "episodes" / args.episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    revise = None
    if args.revise:
        import writers_room
        from creative_director import revise_master_script
        revise = writers_room.reviser(revise_master_script)  # ChatGPT writes when its bridge is up
    try:
        script, result, history = review_and_revise(args.episode, script, revise)
    except ReviewUnavailable as e:
        print(f"STOPPED: {e}")
        sys.exit(2)
    (ep_dir / "master_script.json").write_text(
        json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    save_review(ep_dir, script, result, history)
    for k, v in result["scores"].items():
        print(f"  {k:11s} {v}/10" + ("  <- below bar" if k in result["weak"] else ""))
    print(f"AI story review: {result['verdict'].upper()}")
    sys.exit(0 if result["verdict"] == "pass" else 1)


if __name__ == "__main__":
    main()
