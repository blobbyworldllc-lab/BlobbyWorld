"""
Stage 1 — The Creative Director (Fable 5 API)

Generates the master episode script: plot, dialogue, original song lyrics,
and grade-2 educational hooks, grounded in the character bible.

Usage:
  python pipeline/creative_director.py --episode ep001 --idea "Blobby and Wobble learn to count clouds"

Requires ANTHROPIC_API_KEY in the environment.
Notes:
  - claude-fable-5: thinking is always on (no `thinking` param), and a
    server-side fallback to claude-opus-4-8 is enabled so a rare safety-
    classifier false positive doesn't kill an overnight run.
"""

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import llm  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
BIBLE = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))

MASTER_SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "episode_id": {"type": "string"},
        "title": {"type": "string"},
        "logline": {"type": "string"},
        "educational_hooks": {
            "type": "object",
            "properties": {
                "spelling_words": {"type": "array", "items": {"type": "string"}},
                "math_concept": {"type": "string"},
            },
            "required": ["spelling_words", "math_concept"],
            "additionalProperties": False,
        },
        "story": {
            "type": "object",
            "properties": {
                "goal": {"type": "string"},
                "obstacle": {"type": "string"},
                "resolution": {"type": "string"},
                "lesson": {"type": "string"},
            },
            "required": ["goal", "obstacle", "resolution", "lesson"],
            "additionalProperties": False,
        },
        "song": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "lyrics": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "lyrics"],
            "additionalProperties": False,
        },
        "cold_open_scene_id": {"type": "integer"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "start": {"type": "string"},
                    "end": {"type": "string"},
                    "location": {"type": "string"},
                    "purpose": {"type": "string", "enum": [
                        "hook", "setup", "problem", "attempt", "setback",
                        "song", "solution", "celebration"]},
                    "transition": {"type": "string"},
                    "characters": {"type": "array", "items": {"type": "string"}},
                    "enters": {"type": "array", "items": {"type": "string"}},
                    "exits": {"type": "array", "items": {"type": "string"}},
                    "props": {"type": "array", "items": {"type": "string"}},
                    "action": {"type": "string"},
                    "end_state": {"type": "string"},
                    "lyrics": {"type": "array", "items": {"type": "string"}},
                    "dialogue": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "speaker": {"type": "string"},
                                "line": {"type": "string"},
                            },
                            "required": ["speaker", "line"],
                            "additionalProperties": False,
                        },
                    },
                    "camera": {"type": "string"},
                    "mood": {"type": "string"},
                },
                "required": ["id", "start", "end", "location", "purpose", "transition",
                             "characters", "enters", "exits", "props", "action",
                             "end_state", "lyrics", "dialogue", "camera", "mood"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["episode_id", "title", "logline", "story", "educational_hooks", "song", "scenes",
                 "cold_open_scene_id"],
    "additionalProperties": False,
}


def build_system_prompt() -> str:
    return f"""You are the Creative Director of Blobby World Official, a 4K YouTube
channel for children aged 3-7 (Made for Kids, COPPA-compliant).

CHARACTER BIBLE (authoritative — never contradict it):
{json.dumps(BIBLE, indent=2)}

HARD RULES:
1. 100% ORIGINAL. Never reference, quote, or imitate any third-party
   character, franchise, brand, or existing song. Song lyrics and melodies
   described must be entirely original.
2. DREAM WORLD STANDARD. Every scene is a warm dream world: magic sparkle
   particles, layered depth, constant gentle motion. Kids mesmerized,
   parents trusting, algorithm rewarding.
3. EDUCATION WOVEN IN. Include exactly {CONFIG['education']['spelling_words_per_episode']}
   grade-{CONFIG['education']['grade_level']} spelling words and one math concept from:
   {', '.join(CONFIG['education']['math_concepts'])}. Zoom-Bot delivers the
   learning moments; leave a 2-second pause beat after each question so
   children can answer aloud (drives retention). Learning rides on the plot:
   a word or number appears because the story needs it (the count IS the
   cure), never in a scene that exists only to spell or count. Spell words
   letter by letter only inside the song; elsewhere the word is an object
   on screen (a sign, a label) that the action uses.
   HARD LIMITS (checked automatically): scene 1 opens mid-action with the
   problem already happening (no waking up, greeting, waving or asking the
   viewer); at most 12 words of dialogue in scene 1 and 22 in any other
   scene; no villains, schemes or stealing; only bible characters.
   CAMERA: one simple move per scene (a hold, a slow push-in or a slow pan),
   never a chain of moves or "then". No written words in the picture
   (banners, labels, signs); captions are added in the edit.
4. STRUCTURE. 10-14 scenes, each 10 seconds (one Muse clip per scene; Muse
   clip length is fixed at ~10 s, allowed 8-12), total 100-140 seconds, timeline continuous (each scene starts where the
   previous one ends). First scene must hook within 3 seconds (bright motion +
   direct question to the viewer). Include exactly one song moment.
   SONG SYNC: the song moment is one or more consecutive scenes with purpose
   "song". Each song scene's `lyrics` lists the lines sung over it, in order,
   and together they are exactly `song.lyrics`; every other scene has
   `lyrics: []`. A song scene's `action` acts out its lyrics: if the words
   sing a move (jump, clap, spin, pop), the characters do that move on the
   beat. Keep lyrics short, repetitive and singable (about 2 lines per scene).
   COLD OPEN: `cold_open_scene_id` is the scene whose last seconds make the
   best 3-second teaser before the intro jingle: the funniest or most
   surprising moment (usually the setback gag). Never a solution or
   celebration scene: the teaser must not give away the ending.
   Fill `story` first: one clear goal, one obstacle, the resolution, the lesson.
   Scene `purpose` must follow the arc: hook -> setup -> problem ->
   attempt/setback (at least one) -> solution -> celebration ("song" may sit
   anywhere). The story never goes backwards.
5. SAFETY. No fear, no peril beyond mild suspense, no flashing imagery,
   conflict always resolved with kindness.
6. STORY SPINE (what keeps a 3-year-old watching):
   - Scene 1 shows the goal AND what goes wrong if it fails, on screen
     (e.g. Mom will be back with the cake when the clock hand reaches the top).
     Stakes stay visible and get closer every few scenes.
   - Every attempt is a DIFFERENT physical gag with a BIGGER consequence than
     the last; never the same beat twice ("try a cure, it fails" three times
     in a row is one beat).
   - Every scene is caused by the one before; nothing arrives "by itself"
     (a book slides in -> show who brings it).
   - The solution is discovered by the characters doing something, not told.
     The ending pays off the opening (the opening gag returns, bigger).
   - Each new character gets a reason to arrive and something only they
     can do.
   - Song scenes: one lyric line = one clear action that the words name; no
     extra props or gags during the song.
7. CLEAN FLOW (a 3-year-old must follow it with the sound off):
   - ONE action per scene, in one or two short sentences. No "then ... then".
   - `end_state` says exactly where everyone is, what they hold and what they
     are doing in the last second. The next scene starts from that state.
   - Same `location` as the previous scene unless `transition` explains the
     move (e.g. "Viv and Mom run through the door into the garden").
     `transition` is "" when there is no change of place.
   - Nobody pops in or out: a character new to the scene is listed in
     `enters` and shown arriving; one who leaves is listed in `exits`.
   - A prop is shown arriving the first time it is used and listed in `props`.
   - Max 3 characters on screen. Every shot is new: never reuse a shot.
   - Character names exactly as in the bible (Mom, Viv, Zoom-Bot, Blobbies).
     Never describe their looks in `action`; the bible locks are added
     automatically to every prompt.""" + _learnings_block() + _muse_block()


def _muse_block() -> str:
    """What the video engine renders well and badly (muse_capabilities.json)."""
    from muse_capabilities import text_block
    from prompt_learning import lessons_block
    text = "\n".join(t for t in (text_block(), lessons_block()) if t)
    return ("\n\n" + text + "\nPlan every scene from what renders reliably; never plan what "
            "renders badly.") if text else ""


def _learnings_block() -> str:
    """What real viewers did on past videos (analytics.py), if known."""
    from analytics import learnings_text
    text = learnings_text()
    return ("\n\n" + text + "\nUse these: do more of what holds viewers, avoid what loses "
            "them.") if text else ""


def _user_prompt(episode_id: str, idea: str, outline: dict | None = None) -> str:
    if outline:
        return (f"Write the master script (screenplay) for episode '{episode_id}' from this "
                "APPROVED STORY OUTLINE. The story is final: exactly one scene per beat, in the "
                "same order, with the same purpose, the same characters and the same events. "
                "Add only what a shot needs (location detail, end_state, props, transition, "
                "camera, mood, short dialogue, lyrics). Use the outline's title, story, song "
                f"hook and cold_open_beat (as cold_open_scene_id). Set episode_id to '{episode_id}'.\n\n"
                f"APPROVED OUTLINE:\n{json.dumps(outline, indent=1, ensure_ascii=False)}")
    return (f"Write the master script for episode '{episode_id}'.\n"
            f"Episode idea: {idea}\n"
            f"Set episode_id to '{episode_id}'.")


def generate_master_script(episode_id: str, idea: str, outline: dict | None = None) -> dict:
    if llm.backend(CONFIG) == "claude_code":
        # Runs on your Claude subscription via the Claude Code CLI (no API bill).
        settings = CONFIG.get("llm") or {}
        try:
            return llm.claude_code_json(_user_prompt(episode_id, idea, outline), MASTER_SCRIPT_SCHEMA,
                                        system=build_system_prompt(),
                                        model=settings.get("model"),
                                        timeout=int(settings.get("script_timeout_seconds", 1800)))
        except llm.LLMUnavailable as e:
            raise RuntimeError(f"Script generation could not run: {e}")

    import anthropic

    client = anthropic.Anthropic()
    models = CONFIG["models"]

    with client.beta.messages.stream(
        model=models["creative_director"],
        max_tokens=models["max_tokens_script"],
        betas=[models["fallback_beta"]],
        fallbacks=[{"model": models["fallback"]}],
        system=build_system_prompt(),
        output_config={
            "effort": "high",
            "format": {"type": "json_schema", "schema": MASTER_SCRIPT_SCHEMA},
        },
        messages=[{
            "role": "user",
            "content": _user_prompt(episode_id, idea),
        }],
    ) as stream:
        response = stream.get_final_message()

    if response.stop_reason == "refusal":
        detail = response.stop_details.explanation if response.stop_details else "no detail"
        raise RuntimeError(f"Model declined the request (refusal): {detail}")

    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


FIX_PREFIXES = ("Fix ONLY", "Fix these flow errors")  # mechanical passes -> fast model

# Every episode-level field a note can ask to change (logline, story,
# educational_hooks such as spelling_words / math_concept, song...), not just
# the scenes: a patch that can't carry a field leaves the editor's note on it
# unfixable, round after round.
PATCH_FIELDS = [k for k in MASTER_SCRIPT_SCHEMA["properties"] if k not in ("episode_id", "scenes")]

PATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "changed_scenes": {"type": "array", "items": MASTER_SCRIPT_SCHEMA["properties"]["scenes"]["items"],
                           "description": "only the scenes you changed, complete, with their original id"},
        **{k: MASTER_SCRIPT_SCHEMA["properties"][k] for k in PATCH_FIELDS},
    },
    "required": ["changed_scenes"],
    "additionalProperties": False,
}


def apply_patch(script: dict, patch: dict) -> dict:
    """Merge a revision patch: changed scenes replace theirs by id (order and
    count stay those of the approved outline); any episode-level field given
    replaces the old one."""
    out = json.loads(json.dumps(script))
    by_id = {int(sc["id"]): sc for sc in patch.get("changed_scenes") or []}
    out["scenes"] = [by_id.get(int(sc["id"]), sc) for sc in out["scenes"]]
    for k in PATCH_FIELDS:
        if patch.get(k) not in (None, "", {}):
            out[k] = patch[k]
    return out


def revise_master_script(episode_id: str, script: dict, notes: str) -> dict:
    """Rewrite a script from the story editor's notes (same schema and rules).
    Only the changed scenes come back (much less to write, so much faster);
    the scene list keeps the approved outline's order and count."""
    prompt = (f"Revise the master script for episode '{episode_id}' using these notes. Keep what "
              f"works (especially the strongest moment), fix every note, and keep all rules. "
              f"Return ONLY the scenes you change (each complete, with its original id) in "
              f"changed_scenes, plus any of {', '.join(PATCH_FIELDS)} only if they change "
              f"(complete). Keep the "
              f"same number of scenes, same ids, same order.\n\n"
              f"NOTES:\n{notes}\n\n"
              f"CURRENT SCRIPT:\n{json.dumps(script, ensure_ascii=False, separators=(',', ':'))}")
    if llm.backend(CONFIG) == "claude_code":
        settings = CONFIG.get("llm") or {}
        fast = notes.lstrip().startswith(FIX_PREFIXES)
        try:
            patch = llm.claude_code_json(prompt, PATCH_SCHEMA,
                                         system=build_system_prompt(),
                                         model=llm.fast_model(CONFIG) if fast else settings.get("model"),
                                         timeout=int(settings.get("script_timeout_seconds", 1800)))
        except llm.LLMUnavailable as e:
            raise RuntimeError(f"Script revision could not run: {e}")
        return apply_patch(script, patch)
    raise RuntimeError("Script revision is only wired for llm.backend=claude_code")


def save_master_script(script: dict) -> Path:
    ep_dir = BASE / "episodes" / script["episode_id"]
    ep_dir.mkdir(parents=True, exist_ok=True)
    out = ep_dir / "master_script.json"
    out.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True, help="e.g. ep001")
    ap.add_argument("--idea", required=True, help="one-line episode idea")
    args = ap.parse_args()

    print(f"Creative Director ({CONFIG['models']['creative_director']}) writing {args.episode}...")
    script = generate_master_script(args.episode, args.idea)
    out = save_master_script(script)
    print(f"Master script saved: {out}")
    print(f"  Title : {script['title']}")
    print(f"  Scenes: {len(script['scenes'])}")
    print(f"  Hooks : {script['educational_hooks']}")


if __name__ == "__main__":
    main()
