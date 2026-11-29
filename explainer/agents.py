"""The writer, the fact reviewer and the director: AI agents that argue until a screenplay is good enough.

  topic     -> the writer proposes 8 topics; the reviewer rejects any too close to the last
               30 videos and picks the strongest (channel/history.json keeps the record)
  research  -> the writer gathers facts with web search and a source for each one
  draft     -> the writer writes the script as scenes (see SCRIPT_SCHEMA)
  review    -> two separate reviewers score every draft. The fact reviewer (RUBRIC) checks truth,
               sources, originality and policy. The director (DIRECTOR_RUBRIC) thinks like a top
               2026 space documentary director: hook, an interest beat every ~10 seconds, pacing,
               shot variety, motion, tone and music timing. Below the bar either one lists fixes,
               the writer rewrites, up to MAX_ROUNDS times. Both must pass, or no video is made.
  playbook  -> channel/playbook.md holds what the top-viewed space videos do (market research);
               the writer writes to it and the director scores against it.
  final     -> after rendering, the reviewer checks a sheet of frames plus the numbers
               (length, scene mix, fact checks against live data) before anything uploads.

Runs on Google's Gemini API free tier (GEMINI_API_KEY). If ANTHROPIC_API_KEY is set instead,
Claude is used. The writer and reviewer use different models and different instructions so
the reviewer isn't grading its own work.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_ROUNDS = 4
PASS_EACH, PASS_MEAN = 8, 8.5

PLAYBOOK = ROOT / "channel" / "playbook.md"

RUBRIC = {
    "accuracy": "List every factual claim, including facts inside jokes, break-room lines and bloopers, and tie each "
                "to a primary source in the script's sources (NASA, ESA, ESO, JPL, NASA Exoplanet Archive or a "
                "peer-reviewed paper). Any claim you cannot tie to one, or that is wrong, overstated or out of date, "
                "scores this at most 4 and must be named in fixes. Numbers match the data checks; uncertainty is "
                "said plainly. Made-up gags pass only if they state no false science as fact.",
    "originality": "One specific angle argued from real data or real findings, not a generic fact list. Clearly "
                   "different in topic, title and structure from the last 30 videos.",
    "visuals": "Each shot's picture matches its words and shows nothing false: illustrations are labelled, clips "
               "carry their credit, no logos or identifiable people.",
    "rules": "Follows every rule in VIDEO_RULES.md that touches facts, labels, credits and the owner's workload.",
    "policy": "Meets YouTube rules: no misinformation, no advice, no fake urgency, title and thumbnail text match "
              "the content, AI narration disclosed in the description.",
    "language": "Casual spoken English a 14-year-old follows, never sloppy: jokes and loose wording never bend a "
                "fact. No AI cliches (delve, tapestry, buckle up, mind-blowing, let's dive in).",
}

DIRECTOR_RUBRIC = {
    "hook": "The first 15 seconds would stop a scroller: a concrete image, a surprising claim or a question with "
            "stakes, shown not just said, and a promise the video keeps. No greeting, no 'in this video'.",
    "interest": "Walk the screenplay in 10-second steps (about 25 spoken words). Every step gives something new: "
                "a reveal, a twist, a joke, a number that lands, a new picture or a question. Name any dead stretch.",
    "pacing": "Shots change every 3 to 8 seconds; slow moments are chosen, not accidental. Chapters build, open "
              "loops pay off, the ending lands the answer and stops.",
    "visuals": "Motion in every shot (animation, real footage, growing charts, camera moves), varied shot types, "
               "the key ideas shown as animations rather than told. No long stretch of one kind of shot.",
    "voice": "Sounds like a smart friend talking to 'you': casual, warm, a little funny where it fits (1-3 light "
             "jokes per chapter), never cringe, never lecture-like.",
    "sound": "Music cues fit the beats: calm for explaining, wonder for big reveals, tension before a twist, a "
             "drop to silence for the one line that matters most.",
    "arc": "Plays like a movie: an emotional arc with natural beats - goosebumps (scale, awe, the music swells), "
           "whoa reveals, brain-teasers that make you think, and one moment you'd want to show someone. Each beat "
           "is earned by the story, never announced ('this will blow your mind') or forced.",
    "bloopers": "The video ends with 20 to 40 seconds of labelled, made-up outtakes that are genuinely funny, the "
                "right amount, never forced, and state no false science as fact.",
    "signature": "The channel's own signature device is used as the playbook says, so the video could only come "
                 "from this channel.",
    "story_flow": "One story, not a pile of facts (rule 15): one central question set up in the opening; every "
                  "section answers a piece of it; a spoken bridge into each new world that follows from the last; "
                  "the ending answers the opening question in words and closes every open loop; nothing a viewer "
                  "could skip without losing the thread.",
    "playbook": "Follows every rule in VIDEO_RULES.md and the winning patterns from the research playbook (hooks, "
                "structure, titles) without copying any channel.",
}
DIRECTOR_PASS_EACH, DIRECTOR_PASS_MEAN = 8, 8.5
STORY_FLOW_PASS = 9           # rule 17: story flow must be near-perfect

SCRIPT_SCHEMA = """{
 "title": "under 70 characters, honest, curiosity-driven",
 "description": "2-4 sentences, then 'Narration: AI voice. Script researched and checked by AI agents against the sources below.'",
 "tags": ["..."],
 "format": "question | myth-check | ranking | case-study | comparison | timeline",
 "sources": [{"id": "s1", "name": "...", "url": "https://..."}],
 "checks": [{"fact": "total", "op": ">=", "value": 6000, "said": "more than 6,000 planets"}],
 "scenes": [
   {"narration": "1-4 spoken sentences (or 'lines' for a breakroom scene)", "sources": ["s1"], "label": "optional short on-screen heading",
    "music": "calm | wonder | lift | tension | drop | breakroom (lo-fi groove under break-room and outtake scenes)", "beat": "what keeps the viewer here (director's note)",
    "moment": "optional: goosebumps | whoa | brain | share (where an emotional beat lands)",
    "visual": one visual, or {"kind": "shots", "shots": [visual, visual, ...]} to cut between 2-4 shots
              (each shot can carry "w": its share of the scene's time). Visuals:
      {"kind": "anim", "spec": {"type": "globe", "planet": "earth|jupiter|saturn|neptune|uranus|hot_jupiter|sub_neptune|super_earth|mars|venus|mercury", "heading": "...", "zoom": [1.0, 1.2]}}
      {"kind": "anim", "spec": {"type": "lineup", "title": "...", "items": [{"name": "Earth", "radius": 1, "planet": "earth", "note": "..."}]}}
      {"kind": "anim", "spec": {"type": "transit", "title": "...", "planets": [{"name": "Jupiter-size", "ratio": 0.1}]}}   (ratio = planet radius / star radius; the dip is computed)
      {"kind": "anim", "spec": {"type": "wobble", "title": "...", "planet": "jupiter"}}
      {"kind": "anim", "spec": {"type": "orbits", "title": "...", "star": "Sun", "items": [{"name": "Mercury", "au": 0.39, "planet": "mercury"}]}}
      {"kind": "clip", "svs": 5570, "fallback": <visual>}   (NASA Scientific Visualization Studio movie id)
      {"kind": "clip", "site": "esahubble|esawebb|eso", "id": "heic1603a", "credit": "exact credit line", "page": "https://...", "fallback": <visual>}
      {"kind": "photo", "query": "NASA image library search words", "nasa_id": "optional exact id"}
      {"kind": "video", "query": "NASA video search words", "nasa_id": "optional exact id"}
      {"kind": "chart", "exo": "discoveries_by_year | radius_histogram | period_histogram | distance_histogram"}   (bars grow in)
      {"kind": "chart", "type": "bar", "title": "...", "x": [...], "y": [...], "source_name": "..."}
      {"kind": "anim", "spec": {"type": "scorecard", "world": "archive name, e.g. 55 Cnc e", "name": "display name", "planet": "look: lava|hot_jupiter|super_earth|sub_neptune|...", "rows": ["size", "ground"], "done": [], "total": false}}   (values filled from the archive; reveal rows across several scenes, total last)
      {"kind": "anim", "spec": {"type": "league", "worlds": ["Earth", "51 Peg b", "..."], "title": "THE LEAGUE TABLE"}}
      {"kind": "anim", "spec": {"type": "flyby", "planet": "look", "heading": "Stop 2: 55 Cancri e"}}   (Scout flies past)
      {"kind": "anim", "spec": {"type": "postcard", "name": "...", "sky": "day|dusk|hot|red|pale", "ground": "lava|rock|ocean|clouds|ice", "suns": 1, "sun_size": 0.1, "lines": ["true facts about life there"], "sign": "— Scout"}}
      {"kind": "anim", "spec": {"type": "breakroom", "mode": "break|outtake", "take": 4, "cast": [{"who": "Venus", "tag": "regular cast · surface about 465 °C", "planet": "optional look"}], "gag": {"type": "gust|intruder", "at": 2.0, "planet": "neptune", "card": "NEPTUNE: NOT IN THIS EPISODE"}}}
        A breakroom scene has "lines": [{"who": "Venus", "text": "under 15 words", "fact": "short fact + source, if the line states one"}] instead of narration; each cast member speaks in their own voice.
      {"kind": "stat", "big": "6,000+", "small": "confirmed planets"}   (the number counts up)
      {"kind": "title", "text": "chapter name", "kicker": "optional small line above"}
   }
 ],
 "short": {"title": "...", "scenes": [ ...same scene format, 45-55 seconds total, vertical... ]}
}"""


RULES = ROOT / "VIDEO_RULES.md"


def playbook() -> str:
    """The owner's global video rules plus the research playbook; every agent reads both on every run."""
    parts = [p.read_text(encoding="utf-8") for p in (RULES, PLAYBOOK) if p.exists()]
    return "\n\n".join(parts)


# --------------------------------------------------------------------------
# model calls
# --------------------------------------------------------------------------

def _post(url, body, headers, tries=5):
    data = json.dumps(body).encode()
    for k in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and k < tries - 1:
                time.sleep(20 * (k + 1))      # free tier rate limits: wait and retry
                continue
            raise RuntimeError(f"model call failed {e.code}: {e.read()[:300]!r}")


def ask(role: str, prompt: str, search: bool = False, images: list | None = None) -> str:
    if os.environ.get("ANTHROPIC_API_KEY"):
        model = os.environ["CLAUDE_MODEL"]   # set with ANTHROPIC_API_KEY
        content = [{"type": "text", "text": prompt}]
        for p in images or []:
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                           "data": base64.b64encode(Path(p).read_bytes()).decode()}})
        body = {"model": model, "max_tokens": 16000, "messages": [{"role": "user", "content": content}]}
        if search:
            body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}]
        r = _post("https://api.anthropic.com/v1/messages", body,
                  {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text")
    key = os.environ["GEMINI_API_KEY"]
    model = os.environ.get("GEMINI_REVIEWER_MODEL" if role == "reviewer" else "GEMINI_WRITER_MODEL",
                           "gemini-2.5-pro" if role == "reviewer" else "gemini-2.5-flash")
    parts = [{"text": prompt}]
    for p in images or []:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(Path(p).read_bytes()).decode()}})
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0.4 if role == "reviewer" else 0.8}}
    if search:
        body["tools"] = [{"google_search": {}}]
    r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}", body, {})
    return "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])


def as_json(text: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)


# --------------------------------------------------------------------------
# the loop
# --------------------------------------------------------------------------

def history() -> list:
    p = ROOT / "channel" / "history.json"
    return json.loads(p.read_text()) if p.exists() else []


def choose_topic(niche: str, past: list) -> dict:
    titles = "\n".join(f"- {h['title']} ({h.get('format', '')})" for h in past[-30:]) or "(none yet)"
    ideas = as_json(ask("writer", f"""You run a faceless YouTube channel about {niche}.
Propose 8 video ideas. Each must argue ONE specific, surprising, checkable point that can be shown with
NASA photos and video, charts from public data (NASA Exoplanet Archive, JPL), and code-drawn diagrams.
Mix formats (question, myth-check, ranking, case-study, comparison, timeline). Avoid anything close to:
{titles}
Return JSON: {{"ideas": [{{"title": "...", "angle": "...", "format": "...", "why_now": "..."}}]}}""", search=True))
    pick = as_json(ask("reviewer", f"""You are a tough YouTube editor. Past videos:\n{titles}\n
Candidates:\n{json.dumps(ideas, indent=1)}\nReject any idea too similar to a past video, generic, or hard to
check. Pick the one most likely to hold a curious adult for 10 minutes. Return JSON:
{{"pick": <index>, "reason": "...", "rejected": [{{"index": 0, "why": "..."}}]}}"""))
    return ideas["ideas"][int(pick["pick"])] | {"editor_reason": pick["reason"]}


def write_and_review(topic: dict, niche: str, facts: dict, past: list, log: list) -> dict | None:
    notes = ""
    script = None
    for rnd in range(1, MAX_ROUNDS + 1):
        script = as_json(ask("writer", f"""Write a {niche} YouTube screenplay, 9 to 12 minutes spoken (about 1,400 to
1,800 words of narration), plus a 45-55 second vertical Short that stands on its own.
Voice: a smart friend talking to "you" - casual, warm, a little funny where it fits, never sloppy with facts.
Follow this playbook of what the top-viewed space videos do:
{playbook()}
Topic: {json.dumps(topic)}
Live numbers from the NASA Exoplanet Archive you may use (round them for the ear): {json.dumps(facts)}
Use web search to confirm every other fact. Every scene lists the source ids it relies on.
Visual rules: 35-60 scenes; motion in every shot; no single shot longer than about 8 seconds (split longer
scenes into "shots"); show each key idea as an animation (transit, wobble, orbits, lineup, globe) or a real
NASA/ESA/ESO clip; charts only where a number needs proof; a chapter card every 4-8 scenes; a music cue and a
"beat" note on every scene. Any number you state from the live data must appear in "checks" so code can test
it before upload.
{('Fix everything the editor raised last round:' + chr(10) + notes) if notes else ''}
Return ONLY JSON in this shape:\n{SCRIPT_SCHEMA}""", search=True))
        review = review_script(script, past)
        direction = direct_script(script)
        log.append({"round": rnd, "scores": review["scores"], "fixes": review.get("fixes", []),
                    "director": direction["scores"], "director_fixes": direction.get("fixes", []),
                    "dead_spots": direction.get("dead_spots", []), "beat_map": direction.get("beat_map", [])})
        s, d = review["scores"], direction["scores"]
        facts_ok = (min(s.values()) >= PASS_EACH and sum(s.values()) / len(s) >= PASS_MEAN
                    and not review.get("false_or_unsourced"))
        director_ok = (min(d.values()) >= DIRECTOR_PASS_EACH and sum(d.values()) / len(d) >= DIRECTOR_PASS_MEAN
                       and d.get("story_flow", 0) >= STORY_FLOW_PASS)
        viewer = first_time_viewer(script)
        log[-1]["first_time_viewer"] = viewer
        director_ok = director_ok and not viewer.get("confusions")
        if facts_ok and director_ok:
            script["review"] = log
            return script
        notes = "\n".join(f"- {f}" for f in review.get("fixes", []) + direction.get("fixes", []) +
                          [f"unverified claim, fix or cut: {x}" for x in review.get("false_or_unsourced", [])] +
                          [f"dead spot: {x}" for x in direction.get("dead_spots", [])] +
                          [f"first-time viewer lost at {c.get('at')}: {c.get('what')} -> {c.get('fix')}"
                           for c in viewer.get("confusions", [])])
    return None


def review_script(script: dict, past: list) -> dict:
    titles = "\n".join(f"- {h['title']}" for h in past[-30:]) or "(none yet)"
    rubric = "\n".join(f"- {k}: {v}" for k, v in RUBRIC.items())
    return as_json(ask("reviewer", f"""Owner's rules and playbook:\n{playbook()}\n
You are an adversarial reviewer for a YouTube channel. Your job is to stop
weak, wrong or policy-risky videos. Be strict: an 8 means a professional editor would publish it as is.
Fact-check every claim with web search against primary sources (NASA, ESA, ESO, JPL, NASA Exoplanet Archive,
peer-reviewed papers), including facts inside jokes, break-room lines and bloopers. One wrong fact kills a video,
so any claim you cannot verify there goes in false_or_unsourced and fails the script.
Rubric (score each 1-10):\n{rubric}\nPast titles:\n{titles}\nScript:\n{json.dumps(script)}
Return JSON: {{"scores": {{{', '.join(f'"{k}": 0' for k in RUBRIC)}}}, "fixes": ["specific change", ...],
"false_or_unsourced": ["..."]}}""", search=True))


def direct_script(script: dict) -> dict:
    rubric = "\n".join(f"- {k}: {v}" for k, v in DIRECTOR_RUBRIC.items())
    return as_json(ask("reviewer", f"""You are a top 2026 space documentary director and videographer whose videos
hold viewers to the end. You do not check facts; another reviewer does. You decide whether this screenplay is
interesting every 10 seconds and whether its shots, motion, timing, voice and music would captivate a viewer.
Be strict: an 8 means you would put your name on it as is.
Playbook of what top-viewed space videos do:\n{playbook()}
Rubric (score each 1-10):\n{rubric}\nScreenplay:\n{json.dumps(script)}
Return JSON: {{"scores": {{{', '.join(f'"{k}": 0' for k in DIRECTOR_RUBRIC)}}}, "fixes": ["specific change", ...],
"dead_spots": ["scene N: why a viewer would leave here"],
"beat_map": [{{"scene": 0, "moment": "goosebumps | whoa | brain | share", "natural": true, "why": "..."}}]}}"""))


def check_facts(script: dict, facts: dict) -> list:
    """Code-level gate: every number the script states from live data must still be true."""
    ops = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, "<": lambda a, b: a < b,
           "~": lambda a, b: abs(a - b) <= 0.03 * abs(b) + 0.01}
    bad = []
    for c in script.get("checks", []):
        v = facts.get(c["fact"])
        if v is None or not ops[c["op"]](v, c["value"]):
            bad.append(f"{c['said']}: live value {v} fails {c['op']} {c['value']}")
    return bad


def direct_video(script: dict, sheet: Path, stats: dict) -> dict:
    return as_json(ask("reviewer", f"""You are a top 2026 space documentary director. The image is a contact sheet
of frames from the finished video, in order (one frame every few seconds). Stats: {json.dumps(stats)}.
Title: {script['title']}. Would this hold a viewer? Judge motion and variety between frames, framing, how clean
the animations and text look, and whether any stretch looks like a slideshow.
Rules it must meet:\n{playbook()}
Return JSON: {{"pass": true/false, "score": 1-10, "problems": ["..."]}}""", images=[sheet]))


def review_video(script: dict, sheet: Path, stats: dict) -> dict:
    return as_json(ask("reviewer", f"""Owner's rules:\n{playbook()}\nFinal check before upload. The image is a contact sheet of frames from the
finished video, in order. Stats: {json.dumps(stats)}. Title: {script['title']}.
Check: pictures match the topic, captions readable, nothing broken (black frames, wrong pictures, logos,
identifiable people), the mix is varied and not a slideshow of the same kind of shot.
Return JSON: {{"pass": true/false, "score": 1-10, "problems": ["..."]}}""", images=[sheet]))


QC_RUBRIC = {
    "pictures": "no black, frozen, blank or glitched frames; nothing broken, stretched or mis-cropped; motion between samples",
    "text": "every caption, label, chip, card and credit readable, inside the frame with margin; ANY text touching or overlapping other text or a key picture scores 5 (rule 19); no needless 'illustration'-type labels",
    "sound": "no clipping; true peak -1 dBFS or lower; -20 to -12 LUFS; voice 10 dB or more above music; no unplanned silence",
    "sync": "each caption over its own words; voice starts with its caption; the speaking planet lights up when it talks",
    "cuts": "cuts on sentence boundaries; both sides of each cut make sense; beats land near the beat map",
    "breaks_bloopers": "breaks read as a break and land the joke; first break before 2:00; outtakes 20-40 s, end on a laugh",
    "captions": "7 words or fewer, long enough to read, at most 4.5 words a second, same words as the voice",
}


def render_qc(script: dict, report: dict, sheets: list) -> dict:
    """The render QC agent (rule 14): judges the finished file from code measurements and frame sheets."""
    return as_json(ask("reviewer", f"""You are the render QC lead for a space explainer channel. You check the FINISHED
video, not the script. Code measurements: {json.dumps({k: v for k, v in report.items() if k != 'sheets'})[:12000]}
The images are frame sheets (every 3 s, both sides of every cut, break and outtake scenes each second), each frame
labelled with its time. Title: {script['title']}. Score each part 1-10: {json.dumps(QC_RUBRIC)}.
Any part under 8 fails. Return JSON: {{"scores": {{...}}, "pass": true/false, "fixes": [{{"at": "m:ss", "problem": "...", "fix": "..."}}]}}""",
                       images=sheets[:12]))


INTEREST_PASS = 8


def interest_windows(timeline: list, step: float = 30.0) -> list:
    """Cut the finished timeline into 30-second windows: the words spoken and what is on screen in each."""
    end = max((sc["start"] + sc["dur"] for sc in timeline), default=0.0)
    wins, t = [], 0.0
    while t < end - 1.0:
        w = {"from": round(t, 1), "to": round(min(t + step, end), 1), "said": [], "shows": [], "moments": []}
        for sc in timeline:
            if sc["start"] < w["to"] and sc["start"] + sc["dur"] > w["from"]:
                w["shows"].append(sc["kind"] + (" (break)" if sc.get("break") else ""))
                if sc.get("moment"):
                    w["moments"].append(sc["moment"])
                w["said"] += [x[0] for x in sc.get("sentences", []) if w["from"] <= x[1] < w["to"]]
        wins.append(w)
        t += step
    return wins


def interest_meter(script: dict, timeline: list, sheets: list | None = None) -> dict:
    """The interest meter (rule 16): predicted viewer interest in every 30-second window; any window under 8 fails."""
    wins = interest_windows(timeline)
    return as_json(ask("reviewer", f"""You are a YouTube retention analyst for top space channels. For each 30-second
window of this finished video, predict how interested a typical viewer is (1-10): is it interesting, does it get to
the point, is something new happening, would a viewer click away here? An 8 means almost nobody leaves in this
window. Under 8 fails: give a concrete rewrite (new line, cut, picture or reorder) that keeps every fact true.
Title: {script['title']}. Windows: {json.dumps(wins)[:24000]}
Return JSON: {{"windows": [{{"from": "m:ss", "to": "m:ss", "score": 0, "why": "...", "fix": "only if under 8"}}],
"pass": true/false, "lowest": 0}}""", images=(sheets or [])[:6]))


def first_time_viewer(script: dict, transcript: str | None = None, sheets: list | None = None) -> dict:
    """Rule 17: a viewer who knows nothing of the channel watches cold and lists every point where they got lost."""
    body = transcript or json.dumps([{"scene": i, "said": s.get("narration") or s.get("lines"),
                                      "on_screen": (s.get("visual") or {}).get("kind")}
                                     for i, s in enumerate(script["scenes"])])
    return as_json(ask("reviewer", f"""You are a first-time viewer: basic school science, never seen this channel, no
rules or notes. Go through the video in order and list EVERY point where you got lost: a score you don't understand
part by part, a number on screen that doesn't match what you heard, a jump to the next world that isn't explained,
a term used before it is explained, unclear who is talking, the opening question unclear or not answered.
Title: {script['title']}. Video in order:\n{body[:24000]}
Return JSON: {{"clarity": 1-10, "confusions": [{{"at": "scene N or m:ss", "what": "...", "fix": "smallest line change"}}]}}""",
                       images=(sheets or [])[:6]))

