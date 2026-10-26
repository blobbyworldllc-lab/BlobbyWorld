"""
Writers' room: ChatGPT writes the fixes, Claude judges.

writer = "chatgpt" (default): every rewrite (the punch-up pass, the story
editor's revisions, flow-error fixes) is written by ChatGPT as the full
script JSON, through the chatgpt-integration bridge. Claude stays the story
editor that scores it, and story_lint still checks every rewrite. If the
bridge is down or ChatGPT's reply is not a usable script, that rewrite falls
back to Claude (noted in the log), so an episode never stalls.

writer = "claude": the original setup below (ChatGPT pitches, Claude rewrites).

Two different models catch different boring bits. Each round, ChatGPT
(through your existing chatgpt-integration guest-mode bridge on the laptop,
http://127.0.0.1:5000; free, no API key) reads the script as a rival head
writer of a hit kids' show and pitches: where a 4-year-old would look away,
funnier gags, a stronger first 3 seconds, catchier song lines. Claude then
rewrites with the pitches that fit the show's rules (creative_director's
revise_master_script). A rewrite that breaks the flow rules (story_lint) is
dropped and the previous script kept.

If the bridge is not running, the round is skipped (noted in
writers_room.json) and the AI story editor still reviews the script, so an
episode never stalls on it.

Settings: config.json -> "writers_room": {"enabled", "rounds", "bridge_url"}.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from story_lint import lint  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
DEFAULTS = {"enabled": True, "rounds": 1, "writer": "chatgpt",
            "bridge_url": "http://127.0.0.1:5000", "timeout_seconds": 600}

PUNCH_UP_NOTES = """Make this episode impossible to stop watching for a 3-7 year old:
- fix every moment where a 4-year-old would look away or get confused;
- add or swap in 3-5 funnier physical, sound-off-readable gags and surprises;
- make the first 3 seconds instantly surprising;
- make the song lines catchier, simpler and more repetitive (same meaning);
- keep the two best moments."""

WRITE_PROMPT = """You are the head writer of Blobby World, a hit YouTube show for kids aged 3-7.
Review the episode script (or story outline) below as a tough editor: the notes say what our
story editor wants fixed; also fix anything else you would fix. Then return the FINAL version you
recommend, ready to approve. Return ONLY that full version as one JSON object
with exactly the same keys and structure as the current script (no markdown fences, no
comments, no text before or after the JSON).

SHOW BIBLE AND RULES (follow every rule):
{rules}

WHAT TO FIX:
{notes}

CURRENT SCRIPT:
{script}"""
TOKEN_FILE = Path.home() / ".chatgpt_bridge_server_token"

PITCH_PROMPT = """You are the rival head writer of a hit YouTube show for kids aged 3-7 (think the
best Pixar shorts and top kids' song channels). Below is the script for our next 2-minute
episode as JSON. Your job: make it impossible to stop watching. Be specific and blunt.

Reply in plain text with exactly these sections:
1. LOOK-AWAY MOMENTS: every scene (by id) where a 4-year-old would get bored or confused, and why.
2. FUNNIER: 3-5 concrete visual gags or surprises to add or swap in (physical, readable with
   the sound off, no words needed), each tied to a scene id.
3. HOOK: a stronger first 3 seconds, if ours is not instantly surprising.
4. SONG: catchier, simpler, more repetitive lyric lines if ours are weak (keep the meaning).
5. KEEP: the 2 best moments that must not be touched.

Rules you must respect: one action per 10-second shot, max 3 characters on screen, no fear or
danger, kindness wins, characters act like themselves ({characters}). Don't pitch new
characters, dialogue-heavy scenes or anything that needs explaining.

SCRIPT:
{script}"""


class BridgeUnavailable(Exception):
    pass


def settings() -> dict:
    return {**DEFAULTS, **(CONFIG.get("writers_room") or {})}


def _token() -> str:
    token = os.environ.get("BRIDGE_SERVER_TOKEN") or (
        TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.exists() else "")
    if not token:
        raise BridgeUnavailable(f"no ChatGPT bridge token ({TOKEN_FILE})")
    return token


def bridge_up(s: dict | None = None) -> bool:
    """Is ChatGPT the writer and its bridge answering? (5 s health check)"""
    s = s or settings()
    if s["writer"] != "chatgpt" or not s["enabled"]:
        return False
    url = os.environ.get("BRIDGE_SERVER_URL") or s["bridge_url"]
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=5) as r:
            return json.loads(r.read().decode("utf-8")).get("status") == "ok"
    except (urllib.error.URLError, OSError, ValueError):
        return False


def ask_chatgpt(message: str, session: str, s: dict | None = None) -> str:
    """One message to the chatgpt-integration bridge; the session keeps the
    conversation, so later rounds see earlier ones."""
    s = s or settings()
    url = os.environ.get("BRIDGE_SERVER_URL") or s["bridge_url"]
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=5) as r:
            if json.loads(r.read().decode("utf-8")).get("status") != "ok":
                raise BridgeUnavailable(f"ChatGPT bridge at {url} is not healthy")
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise BridgeUnavailable(f"ChatGPT bridge not running at {url} ({e})")
    body = json.dumps({"message": message, "session": session,
                       "timeout": s["timeout_seconds"]}).encode("utf-8")
    req = urllib.request.Request(f"{url}/ask", data=body, method="POST", headers={
        "Authorization": f"Bearer {_token()}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=s["timeout_seconds"] + 30) as r:
            reply = json.loads(r.read().decode("utf-8")).get("reply", "")
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise BridgeUnavailable(f"ChatGPT bridge error: {e}")
    if not reply.strip():
        raise BridgeUnavailable("ChatGPT returned an empty reply")
    return reply.strip()


def _characters() -> str:
    import canon
    return "; ".join(f"{e['name']}: {e.get('personality') or e.get('role') or ''}".rstrip(": ")
                     for e in canon.BIBLE["characters"].values())


def _parse_script(reply: str, like: dict) -> dict:
    """The JSON object in ChatGPT's reply, checked against the current script's shape."""
    text = reply.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        text = text.rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    script = json.loads(text[start:end + 1])
    missing = [k for k in like if k not in script]
    if missing:
        raise ValueError(f"reply is missing {', '.join(missing)}")
    key = "scenes" if "scenes" in like else "beats"  # a screenplay or a story outline
    item_keys = set(like[key][0]) if like.get(key) else set()
    for sc in script.get(key) or []:
        gaps = item_keys - set(sc)
        if gaps:
            raise ValueError(f"{key[:-1]} {sc.get('id', sc.get('n'))} is missing {', '.join(sorted(gaps))}")
    if not script.get(key):
        raise ValueError(f"reply has no {key}")
    if "episode_id" in like:
        script["episode_id"] = like["episode_id"]
    return script


def chatgpt_write(episode: str, script: dict, notes: str, ask=ask_chatgpt) -> dict:
    """ChatGPT writes the full revised script. Raises BridgeUnavailable or
    ValueError when it can't (caller falls back to Claude)."""
    from creative_director import build_system_prompt
    prompt = WRITE_PROMPT.format(rules=build_system_prompt(), notes=notes,
                                 script=json.dumps(script, indent=1, ensure_ascii=False))
    session = f"blobby-{episode}-writer"
    reply = ask(prompt, session)
    try:
        return _parse_script(reply, script)
    except (ValueError, json.JSONDecodeError) as e:
        reply = ask(f"That reply was not a usable script ({e}). Send ONLY the complete revised "
                    "script as one JSON object, nothing else.", session)
        return _parse_script(reply, script)


def confine_to_scenes(original: dict, revised: dict, allowed: set[int],
                      keep_top_level: bool = False) -> tuple[dict, list[int]]:
    """Keep a targeted rewrite targeted. Only the scenes in `allowed` may differ from `original`;
    every other scene and every top-level field is put back exactly as it was. Returns the confined
    script and the ids of the scenes the writer changed without being asked (ep007, 2026-10-26: a
    one-scene note came back with Zoom-Bot, bed-brushing and a blanket puff in scenes nobody touched)."""
    def same(a: dict, b: dict) -> bool:
        return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)

    old = {int(sc["id"]): sc for sc in original["scenes"]}
    new = {int(sc["id"]): sc for sc in revised.get("scenes", [])}
    strayed = sorted(i for i in old if i not in allowed and i in new and not same(old[i], new[i]))
    merged = [new[int(sc["id"])] if int(sc["id"]) in allowed and int(sc["id"]) in new else sc
              for sc in original["scenes"]]
    base = revised if keep_top_level else original
    return {**base, "scenes": merged}, strayed


def scenes_to_fix(errors: list[str], script: dict) -> set[int]:
    """The scenes a round of flow-error fixes may touch: every scene the errors name, plus each one's
    neighbours (a continuity error is often fixed in the scene before). Errors that name no scene are
    about the whole script, so then every scene is open."""
    import re
    ids = [int(sc["id"]) for sc in script["scenes"]]
    named = {int(n) for e in errors for n in re.findall(r"\bscene (\d+)", e, re.IGNORECASE)} & set(ids)
    if not named:
        return set(ids)
    return {i for n in named for i in (n - 1, n, n + 1)} & set(ids)


def reviser(fallback, ask=ask_chatgpt):
    """The rewrite function the pipeline uses: ChatGPT writes when
    writer=chatgpt, falling back to `fallback` (Claude) per rewrite."""
    if settings()["writer"] != "chatgpt" or not settings()["enabled"]:
        return fallback

    def revise(episode: str, script: dict, notes: str) -> dict:
        try:
            out = chatgpt_write(episode, script, notes, ask=ask)
            print("  rewrite written by ChatGPT")
            return out
        except (BridgeUnavailable, ValueError, json.JSONDecodeError) as e:
            print(f"  ChatGPT could not write this rewrite ({e}); Claude writes it")
            return fallback(episode, script, notes)
    return revise


def punch_up(episode: str, script: dict, revise, ask=ask_chatgpt, rounds: int | None = None) -> tuple[dict, list]:
    """Run the rounds. Returns (script, transcript). Never raises for a
    missing bridge: the transcript says the room was skipped."""
    s = settings()
    rounds = s["rounds"] if rounds is None else rounds
    transcript = []
    if not s["enabled"] or rounds <= 0:
        return script, [{"skipped": "writers_room disabled in config"}]
    if s["writer"] == "chatgpt":
        return _punch_up_by_writing(episode, script, ask, rounds)
    session = f"blobby-{episode}"
    for n in range(1, rounds + 1):
        prompt = PITCH_PROMPT.format(characters=_characters(),
                                     script=json.dumps(script, indent=1, ensure_ascii=False))
        if n > 1:
            prompt = ("Here is the rewrite with your notes applied. Same job: what still drags, "
                      "what could be funnier?\n\n" + prompt)
        try:
            pitch = ask(prompt, session)
        except BridgeUnavailable as e:
            transcript.append({"round": n, "skipped": str(e)})
            print(f"  writers' room: skipped ({e})")
            break
        print(f"  writers' room round {n}: ChatGPT pitched {len(pitch)} chars of notes; rewriting...")
        notes = ("A rival head writer pitched these punch-ups. Use every pitch that makes the episode "
                 "funnier or more gripping AND keeps all the show rules; ignore the rest. Keep the "
                 "KEEP moments.\n\n" + pitch)
        try:
            candidate = revise(episode, script, notes)
        except RuntimeError as e:
            transcript.append({"round": n, "pitch": pitch, "rewrite_failed": str(e)})
            break
        flow = lint(candidate, CONFIG.get("muse"))
        if flow["errors"]:
            transcript.append({"round": n, "pitch": pitch, "rewrite_rejected": flow["errors"][:8]})
            print(f"  rewrite broke {len(flow['errors'])} flow rules; keeping the previous script")
            continue
        script = candidate
        transcript.append({"round": n, "pitch": pitch, "applied": True})
    return script, transcript


def _punch_up_by_writing(episode: str, script: dict, ask, rounds: int) -> tuple[dict, list]:
    transcript = []
    for n in range(1, rounds + 1):
        try:
            candidate = chatgpt_write(episode, script, PUNCH_UP_NOTES, ask=ask)
        except BridgeUnavailable as e:
            transcript.append({"round": n, "skipped": str(e)})
            print(f"  writers' room: skipped ({e})")
            break
        except (ValueError, json.JSONDecodeError) as e:
            transcript.append({"round": n, "writer": "chatgpt", "unusable_reply": str(e)})
            print(f"  writers' room round {n}: ChatGPT's script was unusable ({e})")
            continue
        flow = lint(candidate, CONFIG.get("muse"))
        if flow["errors"]:
            transcript.append({"round": n, "writer": "chatgpt", "rewrite_rejected": flow["errors"][:8]})
            print(f"  ChatGPT's rewrite broke {len(flow['errors'])} flow rules; keeping the previous script")
            continue
        script = candidate
        transcript.append({"round": n, "writer": "chatgpt", "applied": True})
        print(f"  writers' room round {n}: ChatGPT rewrote the script")
    return script, transcript
