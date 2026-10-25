"""
Story flow gate — runs on master_script.json BEFORE any Muse prompt is made.

A toddler must be able to follow the episode without words: every shot
continues from the one before, nobody pops in or out, nothing appears from
nowhere, one action per shot, and the story has a clear goal -> problem ->
attempts -> solution -> celebration spine. Scripts that break these rules are
rejected here, where fixing them costs nothing, instead of after Muse clips
have been generated.

Errors block the episode. Warnings are listed for the human review.

Usage:
  python pipeline/story_lint.py --episode ep007
"""

import argparse
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402

# Story arc order. A scene's purpose may repeat or stay level, never go back
# (e.g. no "problem" after "solution"). "song" can sit anywhere.
PURPOSE_RANK = {
    "hook": 0, "setup": 1, "problem": 2, "attempt": 3, "setback": 3,
    "solution": 4, "celebration": 5,
}
PURPOSES = set(PURPOSE_RANK) | {"song"}

STORY_FIELDS = ["goal", "obstacle", "resolution", "lesson"]
SCENE_FIELDS = ["id", "start", "end", "location", "characters", "purpose", "action", "end_state"]

MAX_CHARACTERS = 3
MAX_ACTION_SENTENCES = 2
MAX_THEN = 1
SIMILAR_ACTION_RATIO = 0.8

# A 10-second shot fits about two short lines; more is a lecture kids watch
# with the sound off and swipe away from.
MAX_DIALOGUE_WORDS = 22
MAX_HOOK_DIALOGUE_WORDS = 12
# Scene 1 must open mid-action, never on a greeting, waking up or a question.
SLOW_OPEN = re.compile(
    r"\b(wakes? up|waking up|asleep|in bed|stretch(es)? and yawn|says hello|greets?|"
    r"waves? (hello|to the (camera|viewer)|at the (camera|viewer))|asks the viewer|"
    r"talks to the (camera|viewer)|introduces|welcome)\b", re.I)
# Toddlers lose the thread with schemes and bad guys: kindness stories only.
VILLAIN = re.compile(r"\b(villain|bad guy|baddie|evil|scheme|schemes|plot to|steals?|stole|"
                     r"kidnap|trap(s|ped)? (them|viv|mom)|sabotage)", re.I)
SPELL_DRILL = re.compile(r"\b[A-Za-z](?:\s?-\s?[A-Za-z]){2,}\b")

# Doing-words a kids' song tells the characters to do. A lyric that sings one
# must be shown in that scene's action, or kids hear "jump" and see nothing.
SONG_MOVES = {
    "jump", "hop", "skip", "spin", "twirl", "turn", "clap", "stomp", "dance", "wave", "wiggle",
    "shake", "pop", "zoom", "fly", "float", "swim", "run", "march", "bounce", "slide", "kick",
    "reach", "stretch", "nod", "blow", "sweep", "roll", "climb", "splash", "tap", "point",
    "hug", "high-five", "count", "sneeze", "roar", "puff",
}


def _seconds(ts: str) -> float:
    parts = [float(p) for p in str(ts).strip().split(":")]
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']+", text.lower()) if len(w) > 3}


def _similar(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= SIMILAR_ACTION_RATIO


def _stem(word: str) -> str:
    w = word.lower().strip("'\".,!?")
    for suffix in ("ing", "es", "ed", "s"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            w = w[: -len(suffix)]
            break
    if len(w) > 3 and w[-1] == w[-2]:  # popping -> popp -> pop
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):  # dance / dances / dancing -> danc
        w = w[:-1]
    return w


MOVE_STEMS = {_stem(m): m for m in SONG_MOVES}


def _norm_line(line: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", line.lower()))


def lint_song(script: dict) -> tuple[list[str], list[str]]:
    """Every lyric line is sung over a song scene, in order, and the moves it
    sings are what that scene shows."""
    errors, warnings = [], []
    lyrics = [l for l in (script.get("song") or {}).get("lyrics") or [] if l.strip()]
    scenes = script.get("scenes") or []
    if not lyrics:
        return errors, warnings
    if not any("lyrics" in sc for sc in scenes):
        warnings.append("song lyrics are not placed on scenes; give each song scene the "
                        "'lyrics' sung over it so the shot can act them out")
        return errors, warnings
    placed = []
    for sc in scenes:
        sid = f"scene {sc.get('id')}"
        lines = [l for l in sc.get("lyrics") or [] if l.strip()]
        if lines and sc.get("purpose") != "song":
            errors.append(f"{sid}: lyrics are sung over a '{sc.get('purpose')}' scene; "
                          "only 'song' scenes carry lyrics")
        if sc.get("purpose") == "song" and not lines:
            errors.append(f"{sid}: song scene with no lyrics; list the lines sung over it")
        action = {_stem(w) for w in re.findall(r"[a-z'-]+", (sc.get("action") or "").lower())}
        for line in lines:
            placed.append(line)
            sung = {MOVE_STEMS[st] for st in map(_stem, re.findall(r"[a-z'-]+", line.lower()))
                    if st in MOVE_STEMS}
            unseen = sorted(m for m in sung if _stem(m) not in action)
            if unseen:
                warnings.append(f"{sid}: the song sings '{line.strip()}' but the action never shows "
                                f"{', '.join(unseen)}; show what the words say")
    if [_norm_line(l) for l in placed] != [_norm_line(l) for l in lyrics]:
        missing = [l for l in lyrics if _norm_line(l) not in {_norm_line(p) for p in placed}]
        detail = f"missing: {'; '.join(missing)}" if missing else "lines are out of order or changed"
        errors.append(f"scene lyrics do not match the song ({detail}); every lyric line must be "
                      "sung over exactly one song scene, in order")
    return errors, warnings


def autofix(script: dict, bible: dict | None = None) -> tuple[dict, list[str]]:
    """Repair mechanical continuity slips in code (no AI round-trip): a
    character who appears in a shot without being listed as entering gets
    added to that shot's `enters`; one who vanishes gets added to the previous
    shot's `exits`. Returns (fixed copy, what changed)."""
    import copy
    script = copy.deepcopy(script)
    changes = []
    scenes = script.get("scenes") or []

    def names(lst):
        out = set()
        for n in lst or []:
            try:
                out.add(canon.canonical_name(n, bible))
            except KeyError:
                pass
        return out
    for prev, sc in zip(scenes, scenes[1:]):
        if str(sc.get("transition") or "").strip():
            continue
        now, before = names(sc.get("characters")), names(prev.get("characters"))
        for n in sorted(now - before - names(sc.get("enters"))):
            sc.setdefault("enters", []).append(n)
            changes.append(f"scene {sc.get('id')}: {n} now enters")
        for n in sorted(before - now - names(prev.get("exits"))):
            prev.setdefault("exits", []).append(n)
            changes.append(f"scene {prev.get('id')}: {n} now exits")
    return script, changes


BRUSHING = re.compile(r"\b(brush(?:es|ed|ing)?|toothbrush(?:es)?)\b", re.I)
TEETH_TALK = re.compile(r"\b(teeth|tooth|mouth|gums|smile)\b", re.I)
BATHROOM = re.compile(r"\b(bathroom|sink|mirror|basin|washroom)\b", re.I)
SLEEPING = re.compile(r"\b(asleep|sleeps|sleeping|falls? asleep|snor\w+|dozes?|dreams?)\b", re.I)
UPRIGHT = re.compile(r"\b(stand\w*|dance\w*|hold\w*|clutch\w*|waves?|sweeps?|jump\w*|skips?|march\w*)\b", re.I)
BODY_GAS = re.compile(r"\b(gas|puffs?|clouds?|smoke|stink\w*|toots?|farts?)\b[^.]{0,60}\b(bottom|butt|behind|rear|"
                      r"back end|tushy|pants)\b|\b(bottom|butt|behind|rear|back end|tushy|pants)\b[^.]{0,60}\b"
                      r"(gas|puffs?|clouds?|smoke|toots?|farts?)\b", re.I)
BRUSHES_OTHER = re.compile(r"\b([A-Z][a-z]+)\b (?:brush(?:es|ing)?|scrub(?:s|bing)?) (?:the )?\b([A-Z][a-z]+)(?:'s)? (?:teeth|tooth)", )


def lint_world(script: dict) -> list[str]:
    """Everyday logic a parent would check, from the screenplay's own words.
    ep007 passed every other gate with teeth brushed in bed, a dragon's teeth
    brushed with Viv's brush and everyone standing 'asleep' holding brushes."""
    errors = []
    scenes = script.get("scenes") or []
    for sc in scenes:
        sid = f"scene {sc.get('id')}"
        action = str(sc.get("action") or "")
        end = str(sc.get("end_state") or "")
        both = f"{action} {end}"
        where = str(sc.get("location") or "")
        if BRUSHING.search(both) and TEETH_TALK.search(both) and not BATHROOM.search(where):
            errors.append(f"{sid}: teeth are brushed in '{where[:50]}'; brushing happens at the bathroom sink "
                          "(add a scene that goes to the bathroom, and one that comes back)")
        if SLEEPING.search(both) and UPRIGHT.search(both):
            errors.append(f"{sid}: someone is asleep or going to sleep while also standing, dancing or holding "
                          "something; asleep means lying in bed with nothing in their hands")
        if BODY_GAS.search(both):
            errors.append(f"{sid}: a puff or gas near a character's bottom reads as a body noise; "
                          "magic must come from a mouth, wand, wings or the sky")
        m = BRUSHES_OTHER.search(both)
        if m and m.group(1) != m.group(2):
            errors.append(f"{sid}: {m.group(1)} brushes {m.group(2)}'s teeth; each character uses their own "
                          "brush on their own teeth")
    return errors


def lint(script: dict, muse: dict | None = None, bible: dict | None = None) -> dict:
    """Return {"errors": [...], "warnings": [...]}; no errors means PASS."""
    muse = muse or {"clip_seconds_min": 10, "clip_seconds_max": 20}
    errors, warnings = [], []

    story = script.get("story") or {}
    for f in STORY_FIELDS:
        if not str(story.get(f) or "").strip():
            errors.append(f"story.{f} is missing: the episode needs a clear {f}")

    scenes = script.get("scenes") or []
    if len(scenes) < 4:
        errors.append(f"only {len(scenes)} scenes; need at least hook, problem, solution, celebration")

    prev = None
    rank = -1
    seen_props: set[str] = set()
    actions: list[tuple[str, str]] = []
    purposes = []

    for i, sc in enumerate(scenes):
        sid = f"scene {sc.get('id', i + 1)}"
        missing = [f for f in SCENE_FIELDS if sc.get(f) in (None, "", [])]
        if missing:
            errors.append(f"{sid}: missing {', '.join(missing)}")
            prev = sc
            continue

        if sc.get("reuse_of"):
            errors.append(f"{sid}: reuses another clip ({sc['reuse_of']}); every shot must be new")

        # Characters: known, few, canonical.
        chars = []
        for name in sc["characters"]:
            try:
                chars.append(canon.canonical_name(name, bible))
            except KeyError:
                errors.append(f"{sid}: unknown character {name!r} (not in character_bible.json)")
        if len(set(chars)) > MAX_CHARACTERS:
            errors.append(f"{sid}: {len(set(chars))} characters on screen; max {MAX_CHARACTERS} "
                          "so toddlers can follow who is doing what")

        # Timing.
        try:
            start, end = _seconds(sc["start"]), _seconds(sc["end"])
            dur = end - start
            if not muse["clip_seconds_min"] <= dur <= muse["clip_seconds_max"]:
                errors.append(f"{sid}: {dur:.1f}s long; Muse shots must be "
                              f"{muse['clip_seconds_min']}-{muse['clip_seconds_max']}s")
            if prev is not None and prev.get("end") and abs(_seconds(prev["end"]) - start) > 0.05:
                errors.append(f"{sid}: starts at {sc['start']} but previous scene ends at "
                              f"{prev['end']} (gap or overlap in the timeline)")
        except ValueError:
            errors.append(f"{sid}: unreadable start/end {sc['start']!r}-{sc['end']!r}")

        # Purpose / story order.
        purpose = sc["purpose"]
        purposes.append(purpose)
        if purpose not in PURPOSES:
            errors.append(f"{sid}: purpose {purpose!r} not one of {sorted(PURPOSES)}")
        elif purpose != "song":
            if PURPOSE_RANK[purpose] < rank:
                errors.append(f"{sid}: '{purpose}' comes after a later story step; "
                              "the story goes backwards here")
            rank = max(rank, PURPOSE_RANK[purpose])

        # One action per shot.
        action = sc["action"].strip()
        sentences = [s for s in re.split(r"[.!?]+", action) if s.strip()]
        thens = len(re.findall(r"\bthen\b", action.lower()))
        if len(sentences) > MAX_ACTION_SENTENCES or thens > MAX_THEN:
            errors.append(f"{sid}: too much happens in one shot ({len(sentences)} sentences, "
                          f"{thens} 'then'); split it so each shot has one clear action")

        for other_id, other_action in actions:
            if _similar(action, other_action):
                errors.append(f"{sid}: action repeats {other_id} almost word for word; "
                              "every shot must show something new")
                break
        actions.append((sid, action))

        # Continuity with the previous shot.
        if prev is not None and all(prev.get(f) for f in ("location", "characters")):
            transition = str(sc.get("transition") or "").strip()
            if sc["location"].strip().lower() != prev["location"].strip().lower() and not transition:
                errors.append(f"{sid}: jumps from '{prev['location']}' to '{sc['location']}' "
                              "with no transition; add a 'transition' that shows how they got there")
            try:
                prev_chars = {canon.canonical_name(n, bible) for n in prev["characters"]}
            except KeyError:
                prev_chars = set()
            now = set(chars)
            enters = set()
            for n in sc.get("enters") or []:
                try:
                    enters.add(canon.canonical_name(n, bible))
                except KeyError:
                    pass
            exits = set()
            for n in prev.get("exits") or []:
                try:
                    exits.add(canon.canonical_name(n, bible))
                except KeyError:
                    pass
            if not transition:
                popped_in = now - prev_chars - enters
                vanished = prev_chars - now - exits
                if popped_in:
                    errors.append(f"{sid}: {', '.join(sorted(popped_in))} appear(s) without "
                                  "entering; list them in 'enters' and show the entrance")
                if vanished:
                    errors.append(f"{sid}: {', '.join(sorted(vanished))} disappear(s) from the "
                                  "previous shot without leaving; list them in that shot's 'exits'")

        # Props must be shown arriving before they are used.
        for prop in sc.get("props") or []:
            p = prop.strip().lower()
            # The opening shot sets the scene: its props are simply there.
            if p and i > 0 and p not in seen_props and p not in action.lower():
                warnings.append(f"{sid}: prop '{prop}' is new but the action never shows it "
                                "arriving; name it in the action so it does not appear from nowhere")
            seen_props.add(p)

        # No lectures: short lines, and spelling only inside the song.
        lines = " ".join(d.get("line", "") for d in sc.get("dialogue") or [])
        words = len(re.findall(r"[A-Za-z0-9']+", lines))
        cap = MAX_HOOK_DIALOGUE_WORDS if i == 0 else MAX_DIALOGUE_WORDS
        if words > cap:
            errors.append(f"{sid}: {words} words of dialogue for a 10-second shot (max {cap}); "
                          "show it instead of saying it")
        if purpose != "song" and SPELL_DRILL.search(lines):
            errors.append(f"{sid}: a letter-by-letter spelling drill outside the song; make the "
                          "word part of the action or put it in the song")
        if VILLAIN.search(action) or VILLAIN.search(lines):
            errors.append(f"{sid}: villain or scheme ({VILLAIN.search(action + ' ' + lines).group(0)!r}); "
                          "keep one simple problem solved with kindness")
        if i == 0 and SLOW_OPEN.search(action):
            errors.append(f"scene 1 opens slowly ({SLOW_OPEN.search(action).group(0)!r}); start "
                          "mid-action with the problem already happening")
        # Physical & Anatomical Plausibility Gates (Preschool Logic)
        full_text = f"{action} {sc.get('end_state', '')}".lower()

        # 1. Sleeping characters must be lying down in bed, never standing or holding active action props
        for name in sc.get("characters", []):
            c_lower = name.lower()
            is_sleeping = bool(re.search(rf"\b{c_lower}\b[^\.;]{{0,60}}\b(asleep|sleep|sleeping)\b", full_text) or
                              re.search(rf"\b(asleep|sleep|sleeping)\b[^\.;]{{0,60}}\b{c_lower}\b", full_text))
            if is_sleeping:
                if re.search(rf"\b{c_lower}\b[^\.;]{{0,60}}\b(stand|standing|stands)\b", full_text) or \
                   re.search(rf"\b(stand|standing|stands)\b[^\.;]{{0,60}}\b{c_lower}\b", full_text):
                    errors.append(f"{sid}: {name} cannot sleep while standing; sleeping characters must be tucked in or lying down in bed")
                if "toothbrush" in full_text and ("hold" in full_text or "holding" in full_text) and \
                   re.search(rf"\b{c_lower}\b[^\.;]{{0,60}}\b(hold|holding)\b[^\.;]{{0,30}}\b(brush|toothbrush)\b", full_text):
                    errors.append(f"{sid}: {name} cannot hold a toothbrush while asleep; toothbrushes must be set down on the nightstand or sink")

        # 2. Puff / Gas / Smoke anatomical origin: must explicitly emerge from mouth / yawn / burp
        if any(w in full_text for w in ("puff", "smoke", "gas")):
            if any(w in full_text for w in ("blanket", "lower body", "bedding", "groin", "under the blanket")):
                errors.append(f"{sid}: puffs or smoke must emerge strictly from the character's open mouth (burp/yawn), never from blankets, bedding, or the lower body")

        # 3. Toothbrush hygiene and autonomy: characters brush their own teeth, no cross-brushing
        if "brush" in full_text and "teeth" in full_text:
            if re.search(r"\b(viv|wibbles|mom)\s+(brushes|scrubs|sweeps\s+brush\s+toward)\s+(flamewelp|dragon)", full_text):
                errors.append(f"{sid}: cross-brushing violation; characters must hold and brush their own teeth independently, never shove a brush into another character's mouth")

        prev = sc

    # Arc shape.
    core = [p for p in purposes if p != "song"]
    if core:
        if core[0] != "hook":
            errors.append("first scene must be the hook (something surprising in the first seconds)")
        if core[-1] != "celebration":
            errors.append("last scene must be the celebration (satisfying, rewatchable ending)")
        for needed in ("problem", "solution"):
            if needed not in core:
                errors.append(f"no '{needed}' scene: the story has no clear {needed}")
        if "problem" in core and "solution" in core and not ({"attempt", "setback"} & set(core)):
            warnings.append("problem is solved straight away; add an attempt or setback so there are stakes")

    cold = script.get("cold_open_scene_id")
    by_id = {sc.get("id"): sc for sc in scenes}
    if cold is None:
        warnings.append("no cold_open_scene_id: the teaser before the intro will be picked "
                        "automatically from the setback")
    elif cold not in by_id:
        errors.append(f"cold_open_scene_id {cold} is not a scene in this script")
    elif by_id[cold].get("purpose") in ("solution", "celebration"):
        errors.append(f"cold open uses scene {cold} ({by_id[cold]['purpose']}): the teaser before "
                      "the intro would give away the ending; pick the funniest setback instead")

    errors += lint_world(script)
    song_errors, song_warnings = lint_song(script)
    errors += song_errors
    warnings += song_warnings
    return {"errors": errors, "warnings": warnings}


def lint_episode(episode: str) -> dict:
    config = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    ep_dir = BASE / "episodes" / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    result = lint(script, config.get("muse"))
    result["verdict"] = "fail" if result["errors"] else "pass"
    (ep_dir / "story_review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    result = lint_episode(args.episode)
    for e in result["errors"]:
        print(f"ERROR   {e}")
    for w in result["warnings"]:
        print(f"WARNING {w}")
    print(f"\nStory gate: {result['verdict'].upper()} "
          f"({len(result['errors'])} errors, {len(result['warnings'])} warnings)")
    sys.exit(1 if result["errors"] else 0)


if __name__ == "__main__":
    main()
