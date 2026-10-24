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
from story_lint import lint  # noqa: E402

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
}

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
        "overall_notes": {"type": "array", "items": {"type": "string"}},
        "strongest_moment": {"type": "string"},
    },
    "required": ["scores", "scene_notes", "overall_notes", "strongest_moment"],
    "additionalProperties": False,
}


class ReviewUnavailable(Exception):
    """The reviewer could not run; the script is NOT passed."""


def _settings() -> dict:
    return {"min_score": 7, "max_revisions": 3, **(CONFIG.get("story_review") or {})}


OUTLINE_NOTE = (
    "This is the STORY OUTLINE (the plan, one line per 10-second beat), written before any "
    "screenplay. Judge the story itself: is it gripping, simple, logical, funny, earned? "
    "Shot detail, dialogue and camera come later; don't mark them down for being absent. "
    "scene_notes use the beat number as scene_id.\n\n")


def build_prompt(script: dict, kind: str = "script") -> str:
    cast = "\n".join(f"- {e['name']}: {e.get('role', '')}"
                     + (f" ({e['locks']['age']})" if (e.get("locks") or {}).get("age") else "")
                     + (f"; {e['personality']}" if e.get("personality") else "")
                     for e in canon.BIBLE["characters"].values())
    rubric = "\n".join(f"- {k}: {v}" for k, v in CRITERIA.items())
    return (
        "You are the head story editor for Blobby World, a YouTube channel for children "
        "aged 2-6 aiming for episodes good enough to reach a million views. Review this "
        f"episode {'outline' if kind == 'outline' else 'script'} as a tough, specific editor.\n\n"
        + (OUTLINE_NOTE if kind == "outline" else "")
        + f"CAST:\n{cast}\n\n"
        "Score each criterion 1-10 (7 = good enough to ship, 9+ = hit quality). Be honest; "
        "a generous score lets a weak episode spend production time.\n"
        f"{rubric}\n\n"
        "For every scene that drags the score down, give scene_notes: the concrete problem "
        "and a concrete fix (what to show instead), keeping each shot to one action of about "
        "10 seconds and the same characters unless the fix needs a change. overall_notes: "
        "the 1-4 most important whole-episode changes. strongest_moment: the best beat, so a "
        "rewrite keeps it.\n"
        "Production notes (not script problems): cold_open_scene_id is played automatically "
        "as a 3-second teaser BEFORE scene 1 and the intro jingle; voices, music and captions "
        "are added in the edit; each shot continues from the previous shot's end_state.\n\n"
        + (f"{learnings}\nJudge the script against these real-viewer lessons too.\n\n"
           if (learnings := learnings_text()) else "")
        + f"SCRIPT:\n{json.dumps(script, indent=2, ensure_ascii=False)}"
    )


class StoryNotPassed(Exception):
    """The script about to be produced is not the one the story editor passed."""


def script_sha(script: dict) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(script, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def save_review(ep_dir: Path, script: dict, review: dict, history: list) -> None:
    """Write story_ai_review.json, locked to this exact script."""
    (Path(ep_dir) / "story_ai_review.json").write_text(json.dumps(
        {**review, "history": history, "script_sha": script_sha(script)},
        indent=2, ensure_ascii=False), encoding="utf-8")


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
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    if review.get("script_sha") != script_sha(script):
        raise StoryNotPassed(f"{ep_dir.name}: master_script.json changed after the story review "
                             "passed; review it again")


def review(script: dict, ask=llm.claude_code_json, kind: str = "script") -> dict:
    settings = CONFIG.get("llm") or {}
    try:
        result = ask(build_prompt(script, kind), REVIEW_SCHEMA, model=settings.get("model"),
                     timeout=int(settings.get("timeout_seconds", 900)))
    except llm.LLMUnavailable as e:
        raise ReviewUnavailable(f"story review could not run: {e}")
    scores = result.get("scores") or {}
    missing = [k for k in CRITERIA if not isinstance(scores.get(k), int)]
    if missing:
        raise ReviewUnavailable(f"story review returned no score for: {', '.join(missing)}")
    floor = _settings()["min_score"]
    result["weak"] = [k for k in CRITERIA if scores[k] < floor]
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


def review_and_revise(episode: str, script: dict, revise=None, ask=llm.claude_code_json,
                      max_revisions: int | None = None, kind: str = "script",
                      check=None, autofix=None) -> tuple[dict, dict, list]:
    """Review; while it fails and revisions remain, rewrite with the notes.
    A rewrite that breaks the flow rules (story_lint, or `check` for an
    outline) is rejected too. Returns (final_script, final_review, history)."""
    if max_revisions is None:
        max_revisions = int(_settings()["max_revisions"])
    if check is None:
        def check(candidate):
            return lint(candidate, CONFIG.get("muse"))
    result = review(script, ask=ask, kind=kind)
    history = [{"attempt": 0, "scores": result["scores"], "verdict": result["verdict"],
                "weak": result["weak"]}]
    notes = revision_notes(result) if result["verdict"] == "fail" else ""
    revisions = 0
    while result["verdict"] == "fail" and revise is not None and revisions < max_revisions:
        revisions += 1
        print(f"  story review: fail ({', '.join(result['weak'])}); revision {revisions}...")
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
        if flow["errors"]:
            # Rewrite broke the flow rules: send it straight back with those
            # added; no point re-reviewing a script that can't be produced.
            history.append({"attempt": revisions, "rewrite_rejected": flow["errors"][:8]})
            print(f"  rewrite broke {len(flow['errors'])} flow rules; sending back")
            notes = (revision_notes(result) + "\nYour last rewrite broke these flow rules; "
                     "fix them too:\n- " + "\n- ".join(flow["errors"][:8]))
            continue
        script = candidate
        result = review(script, ask=ask, kind=kind)
        history.append({"attempt": revisions, "scores": result["scores"],
                        "verdict": result["verdict"], "weak": result["weak"]})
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
