"""
Stage 1: the story outline. Planned and rated before any screenplay.

The cheapest place to fix a story is a one-page plan. The outline is 10-13
beats, one line each (what happens, who, where, why it follows), plus the
goal, obstacle, resolution, lesson and the song hook. It must pass:

  1. outline_lint (code): beat count, arc order (hook first, celebration last,
     problem and solution present, an attempt/setback in between), max 3
     characters per beat, bible characters only, beat 1 not a slow open, no
     villains, one short sentence-pair per beat.
  2. The story editor (story_review, outline mode): every criterion >= 7,
     with up to 3 rewrites (ChatGPT writes them when its bridge is up).

Only then is the screenplay written, from this exact outline
(creative_director.generate_master_script(outline=...)), and the lock chain
(outline_review.json sha -> script's outline_sha -> story_ai_review.json
sha) is checked before any Muse prompt is built.

  python pipeline/outline.py --episode ep008 --idea "..."
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import llm  # noqa: E402
import muse_capabilities  # noqa: E402
from story_lint import PURPOSE_RANK, PURPOSES, SLOW_OPEN, VILLAIN  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
MIN_BEATS, MAX_BEATS = 10, 13
# One action a 3-year-old can follow per 10-second beat (the editor's most
# repeated note on Episode 7): short, no "then", no comma chains.
MAX_BEAT_WORDS = 22
MAX_BEAT_COMMAS = 2
# Few running gags/devices the whole episode hangs on (stink cloud, clock...).
MAX_RUNNING_GAGS = 3

OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "logline": {"type": "string"},
        "story": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in ("goal", "obstacle", "resolution", "lesson")},
            "required": ["goal", "obstacle", "resolution", "lesson"],
            "additionalProperties": False,
        },
        "song_hook": {"type": "string", "description": "the 2-line chorus and the move kids copy"},
        "cold_open_beat": {"type": "integer"},
        "running_gags": {"type": "array", "items": {"type": "string"},
                         "description": f"the <= {3} visual gags/devices the episode uses; beats use only these"},
        "beats": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "n": {"type": "integer"},
                "purpose": {"type": "string", "enum": sorted(PURPOSES)},
                "what_happens": {"type": "string"},
                "who": {"type": "array", "items": {"type": "string"}},
                "where": {"type": "string"},
                "because": {"type": "string", "description": "how the previous beat causes this one"},
            },
            "required": ["n", "purpose", "what_happens", "who", "where", "because"],
            "additionalProperties": False}},
    },
    "required": ["title", "logline", "story", "song_hook", "cold_open_beat", "running_gags", "beats"],
    "additionalProperties": False,
}


class OutlineNotPassed(Exception):
    pass


def sha(obj: dict) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def outline_lint(outline: dict) -> dict:
    """Code checks on the plan. {"errors": [...], "warnings": [...]}."""
    errors = []
    beats = outline.get("beats") or []
    if not MIN_BEATS <= len(beats) <= MAX_BEATS:
        errors.append(f"{len(beats)} beats; plan {MIN_BEATS}-{MAX_BEATS} (one per 10-second shot)")
    for k in ("goal", "obstacle", "resolution", "lesson"):
        if not str((outline.get("story") or {}).get(k) or "").strip():
            errors.append(f"story.{k} is missing")
    rank, purposes = -1, []
    for i, b in enumerate(beats):
        bid = f"beat {b.get('n', i + 1)}"
        text = b.get("what_happens", "")
        purposes.append(b.get("purpose"))
        if b.get("purpose") != "song" and b.get("purpose") in PURPOSE_RANK:
            if PURPOSE_RANK[b["purpose"]] < rank:
                errors.append(f"{bid}: '{b['purpose']}' after a later story step; the story goes backwards")
            rank = max(rank, PURPOSE_RANK[b["purpose"]])
        who = []
        for name in b.get("who") or []:
            try:
                who.append(canon.canonical_name(name))
            except KeyError:
                errors.append(f"{bid}: {name!r} is not a bible character")
        if len(set(who)) > 3:
            errors.append(f"{bid}: {len(set(who))} characters; max 3 on screen")
        if len([x for x in re.split(r"[.!?]+", text) if x.strip()]) > 2:
            errors.append(f"{bid}: more than one thing happens; one beat = one action")
        else:
            has_then = bool(re.search(r"\bthen\b", text, re.I))
            words, commas = len(text.split()), text.count(",")
            if has_then or commas > MAX_BEAT_COMMAS or words > MAX_BEAT_WORDS:
                detail = f"{words} words, {commas} commas" + (", uses 'then'" if has_then else "")
                errors.append(f"{bid}: too busy ({detail}); one action in {MAX_BEAT_WORDS} "
                              "words or fewer, no 'then'")
        if VILLAIN.search(text):
            errors.append(f"{bid}: villain or scheme ({VILLAIN.search(text).group(0)!r})")
        for hard in muse_capabilities.matches(text):
            errors.append(f"{bid}: Muse renders this badly ({hard['what']}; phrase {hard['phrase']!r})"
                          + (f"; instead: {hard['instead']}" if hard.get("instead") else ""))
        if i == 0 and SLOW_OPEN.search(text):
            errors.append(f"beat 1 opens slowly ({SLOW_OPEN.search(text).group(0)!r}); start mid-action")
        if i > 0 and not str(b.get("because") or "").strip():
            errors.append(f"{bid}: no 'because'; every beat must be caused by the one before")
    core = [p for p in purposes if p != "song"]
    if core:
        if core[0] != "hook":
            errors.append("beat 1 must be the hook")
        if core[-1] != "celebration":
            errors.append("the last beat must be the celebration")
        for need in ("problem", "solution"):
            if need not in core:
                errors.append(f"no '{need}' beat")
        if not {"attempt", "setback"} & set(core):
            errors.append("no attempt or setback: the win isn't earned")
    gags = outline.get("running_gags")
    if not gags:
        errors.append(f"list the running gags (max {MAX_RUNNING_GAGS}) the episode hangs on")
    elif len(gags) > MAX_RUNNING_GAGS:
        errors.append(f"{len(gags)} running gags; keep {MAX_RUNNING_GAGS} or fewer so a 3-year-old can follow")
    if "song" not in purposes:
        errors.append("no song beat")
    cold = outline.get("cold_open_beat")
    if cold is not None:
        match = [b for b in beats if b.get("n") == cold]
        if not match:
            errors.append(f"cold_open_beat {cold} is not a beat")
        elif match[0].get("purpose") in ("solution", "celebration"):
            errors.append("the cold open would give away the ending")
    return {"errors": errors, "warnings": []}


def _prompt(episode: str, idea: str) -> str:
    from creative_director import build_system_prompt
    return (f"Plan the story for episode '{episode}' as an OUTLINE before any screenplay: "
            f"{MIN_BEATS}-{MAX_BEATS} beats, one per 10-second shot, each ONE short sentence of "
            f"what the viewer SEES: one action, {MAX_BEAT_WORDS} words or fewer, no 'then', "
            f"no comma chains. Pick at most {MAX_RUNNING_GAGS} running_gags (visual devices) and "
            "use only those. Each beat: who is in it (max 3), where, and 'because' "
            "(how the previous beat causes it). Fill story, song_hook (the 2-line chorus and "
            "the move kids copy) and cold_open_beat (the funniest beat, never the ending).\n"
            f"Follow every rule in the system prompt.\n\nEpisode idea: {idea}"), build_system_prompt()


def _ask(prompt: str, system: str, ask, model: str | None = None) -> dict:
    s = CONFIG.get("llm") or {}
    try:
        return ask(prompt, OUTLINE_SCHEMA, system=system, model=model or s.get("model"),
                   timeout=int(s.get("script_timeout_seconds", 1800)))
    except llm.LLMUnavailable as e:
        raise RuntimeError(f"Outline could not be written: {e}")


def generate(episode: str, idea: str, ask=llm.claude_code_json) -> dict:
    prompt, system = _prompt(episode, idea)
    return _ask(prompt, system, ask)


def claude_revise(episode: str, outline: dict, notes: str, ask=llm.claude_code_json) -> dict:
    from creative_director import FIX_PREFIXES, build_system_prompt
    fast = notes.lstrip().startswith(FIX_PREFIXES)  # rule fixes are mechanical: fast model
    prompt = (f"Revise this story OUTLINE for episode '{episode}' with the notes. Change only the "
              "beats and fields the notes are about and copy everything else word for word. "
              f"Every beat stays ONE action, {MAX_BEAT_WORDS} words or fewer, at most "
              f"{MAX_BEAT_COMMAS} commas, no 'then': when a fix adds something, cut something "
              "from that beat or move it to another beat. Keep the same fields and every outline "
              "rule.\n\n"
              f"NOTES:\n{notes}\n\nOUTLINE:\n{json.dumps(outline, ensure_ascii=False, separators=(',', ':'))}")
    return _ask(prompt, build_system_prompt(), ask, model=llm.fast_model(CONFIG) if fast else None)


def _too_busy(beat: dict) -> bool:
    text = beat.get("what_happens", "")
    return (len([x for x in re.split(r"[.!?]+", text) if x.strip()]) > 2
            or len(text.split()) > MAX_BEAT_WORDS or text.count(",") > MAX_BEAT_COMMAS
            or re.search(r"\bthen\b", text, re.I) is not None)


def keep_tight_beats(new: dict, old: dict) -> dict:
    """A rewrite that made a beat too busy keeps that beat's previous (passing)
    version instead of being thrown away whole; other beats keep their fixes."""
    before = {b.get("n"): b for b in old.get("beats") or []}
    beats = []
    for b in new.get("beats") or []:
        prev = before.get(b.get("n"))
        beats.append(dict(prev) if _too_busy(b) and prev and not _too_busy(prev) else b)
    return {**new, "beats": beats}


def plan(episode: str, idea: str, episodes_dir: Path | None = None, ask=llm.claude_code_json,
         revise=None, draft: dict | None = None) -> dict:
    """Write (or take `draft`), check and rate the outline; save it locked.
    A given draft gets exactly the same rule checks, editor scoring and
    rewrites as a generated one. Raises OutlineNotPassed."""
    import story_review
    import writers_room
    ep_dir = Path(episodes_dir or BASE / "episodes") / episode
    ep_dir.mkdir(parents=True, exist_ok=True)
    outline = draft if draft is not None else generate(episode, idea, ask)
    fixes = 0
    while outline_lint(outline)["errors"] and fixes < 2:
        fixes += 1
        errs = outline_lint(outline)["errors"]
        print(f"  outline: {len(errs)} rule error(s); fixing ({fixes})...")
        outline = claude_revise(episode, outline, "Fix ONLY these errors:\n- " + "\n- ".join(errs), ask)
    if outline_lint(outline)["errors"]:
        _save(ep_dir, outline, {"verdict": "fail", "lint": outline_lint(outline)["errors"]}, [])
        raise OutlineNotPassed("outline breaks the rules: " + "; ".join(outline_lint(outline)["errors"]))
    base = revise or writers_room.reviser(lambda e, o, n: claude_revise(e, o, n, ask))

    def revise(e, o, n):
        return keep_tight_beats(base(e, o, n), o)
    try:
        own_fix = ({} if writers_room.bridge_up() else
                   {"fix_schema": OUTLINE_SCHEMA, "apply_fix": lambda o, f: keep_tight_beats(f, o)})
        outline, result, history = story_review.review_and_revise(
            episode, outline, revise=revise, ask=ask, kind="outline", check=outline_lint, **own_fix)
    except story_review.ReviewUnavailable as e:
        raise OutlineNotPassed(f"outline review could not run ({e}); not passed")
    _save(ep_dir, outline, result, history)
    if result["verdict"] != "pass":
        raise OutlineNotPassed("outline below the bar: " + ", ".join(
            f"{k} {v}" for k, v in result["scores"].items()) + f" (notes in {ep_dir.name}/outline_review.json)")
    return outline


def _save(ep_dir: Path, outline: dict, result: dict, history: list) -> None:
    (ep_dir / "outline.json").write_text(json.dumps(outline, indent=2, ensure_ascii=False), encoding="utf-8")
    (ep_dir / "outline_review.json").write_text(json.dumps(
        {**result, "history": history, "outline_sha": sha(outline)}, indent=2, ensure_ascii=False),
        encoding="utf-8")


def require_passed(ep_dir: Path) -> dict:
    """The passed outline, unchanged since review; raises OutlineNotPassed."""
    ep_dir = Path(ep_dir)
    o, r = ep_dir / "outline.json", ep_dir / "outline_review.json"
    if not o.exists() or not r.exists():
        raise OutlineNotPassed(f"{ep_dir.name}: no approved story outline; plan the story first "
                               f"(run_pipeline.py --episode {ep_dir.name} --idea ...)")
    outline, review = json.loads(o.read_text(encoding="utf-8")), json.loads(r.read_text(encoding="utf-8"))
    if review.get("verdict") != "pass":
        raise OutlineNotPassed(f"{ep_dir.name}: the story outline has not passed review")
    if review.get("outline_sha") != sha(outline):
        raise OutlineNotPassed(f"{ep_dir.name}: outline.json changed after its review; review it again")
    return outline


def follows(script: dict, outline: dict) -> list[str]:
    """The screenplay must realise the approved outline beat for beat."""
    scenes, beats = script.get("scenes") or [], outline.get("beats") or []
    if len(scenes) != len(beats):
        return [f"screenplay has {len(scenes)} scenes but the approved outline has {len(beats)} "
                "beats; one scene per beat (change the outline first to change the story)"]
    errors = []
    for i, (sc, b) in enumerate(zip(scenes, beats), 1):
        if sc.get("purpose") != b.get("purpose"):
            errors.append(f"scene {i} is '{sc.get('purpose')}' but outline beat {i} is "
                          f"'{b.get('purpose')}'; keep the approved story")
        try:
            want = {canon.canonical_name(n) for n in b.get("who") or []}
            have = {canon.canonical_name(n) for n in sc.get("characters") or []}
        except KeyError:
            continue
        if want and not want <= have:
            errors.append(f"scene {i} drops {', '.join(sorted(want - have))} from outline beat {i}")
    return errors


def restore_cast(script: dict, outline: dict) -> dict:
    """Mechanical fix for 'scene N drops X from outline beat N': put back the characters the approved
    outline names (a rewrite should never need an AI round-trip to un-drop a cast member)."""
    import copy
    out = copy.deepcopy(script)
    for sc, b in zip(out.get("scenes") or [], outline.get("beats") or []):
        try:
            want = [canon.canonical_name(n) for n in b.get("who") or []]
            have = {canon.canonical_name(n) for n in sc.get("characters") or []}
        except KeyError:
            continue
        for name in want:
            if name not in have:
                sc.setdefault("characters", []).append(name)
                have.add(name)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--idea", required=True)
    ap.add_argument("--draft", help="outline JSON to check and rate instead of writing one")
    args = ap.parse_args()
    draft = json.loads(Path(args.draft).read_text(encoding="utf-8")) if args.draft else None
    try:
        o = plan(args.episode, args.idea, draft=draft)
    except (OutlineNotPassed, RuntimeError) as e:
        print(f"STOPPED: {e}")
        sys.exit(1)
    print(f"Outline passed: {o['title']} ({len(o['beats'])} beats)")


if __name__ == "__main__":
    main()
