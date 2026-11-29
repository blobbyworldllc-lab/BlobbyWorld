"""The writer and the reviewer: two AI agents that argue until a script is good enough.

  topic     -> the writer proposes 8 topics; the reviewer rejects any too close to the last
               30 videos and picks the strongest (channel/history.json keeps the record)
  research  -> the writer gathers facts with web search and a source for each one
  draft     -> the writer writes the script as scenes (see SCRIPT_SCHEMA)
  review    -> a separate reviewer scores it against RUBRIC; below the bar it lists fixes,
               the writer rewrites, up to MAX_ROUNDS times. A script that never passes is
               not made into a video (the week is skipped and reported).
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

RUBRIC = {
    "accuracy": "Every factual claim is true, specific and tied to a listed source; numbers match the data checks; "
                "nothing is overstated; uncertainty is said plainly.",
    "hook": "The first 15 seconds pose a concrete question or surprise the video then answers. No 'in this video', "
            "no greeting, no channel plug.",
    "structure": "Clear chapters that build an argument, open loops paid off, varied pacing, 8 to 14 minutes. "
                 "The ending lands the answer, then stops.",
    "originality": "One specific angle argued from real data or real findings, not a generic fact list. Clearly "
                   "different in topic, title and structure from the last 30 videos.",
    "visuals": "Each scene's picture matches its words. At least 40 percent of scenes are charts or diagrams made "
               "for this video. No logos, no identifiable people, illustrations labelled as illustrations.",
    "policy": "Meets YouTube rules: no misinformation, no advice, no fake urgency, title and thumbnail text match "
              "the content, AI narration disclosed in the description.",
    "language": "Natural spoken English a 14-year-old follows: short sentences, concrete images, numbers rounded "
                "for the ear. No filler and no AI cliches (delve, tapestry, buckle up, mind-blowing, let's dive in).",
}

SCRIPT_SCHEMA = """{
 "title": "under 70 characters, honest, curiosity-driven",
 "description": "2-4 sentences, then 'Narration: AI voice. Script researched and checked by AI agents against the sources below.'",
 "tags": ["..."],
 "format": "question | myth-check | ranking | case-study | comparison | timeline",
 "sources": [{"id": "s1", "name": "...", "url": "https://..."}],
 "checks": [{"fact": "total", "op": ">=", "value": 6000, "said": "more than 6,000 planets"}],
 "scenes": [
   {"narration": "1-4 spoken sentences", "sources": ["s1"], "label": "optional short on-screen heading",
    "visual": one of
      {"kind": "title", "text": "chapter name", "kicker": "optional small line above"}
      {"kind": "photo", "query": "NASA image library search words", "nasa_id": "optional exact id"}
      {"kind": "video", "query": "NASA video search words", "nasa_id": "optional exact id"}
      {"kind": "chart", "exo": "discoveries_by_year | radius_histogram | period_histogram | distance_histogram"}
      {"kind": "chart", "type": "bar", "title": "...", "x": [...], "y": [...], "source_name": "..."}
      {"kind": "diagram", "type": "scale", "title": "...", "items": [{"name": "Earth", "radius": 1, "note": "..."}]}
      {"kind": "diagram", "type": "orbits", "title": "...", "star": "Sun", "items": [{"name": "Mercury", "au": 0.39}]}
      {"kind": "stat", "big": "6,000+", "small": "confirmed planets"}
   }
 ],
 "short": {"title": "...", "scenes": [ ...same scene format, 45-55 seconds total, vertical... ]}
}"""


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
        script = as_json(ask("writer", f"""Write a {niche} YouTube script, 9 to 12 minutes spoken (about 1,400 to
1,800 words of narration), plus a 45-55 second vertical Short that stands on its own.
Topic: {json.dumps(topic)}
Live numbers from the NASA Exoplanet Archive you may use (round them for the ear): {json.dumps(facts)}
Use web search to confirm every other fact. Every scene lists the source ids it relies on.
Visual rules: 25-45 scenes; at least 40 percent chart or diagram scenes; NASA photo/video search words that will
find the right picture; a chapter title card every 3-6 scenes. Any number you state from the live data must
appear in "checks" so code can test it before upload.
{('Fix everything the editor raised last round:' + chr(10) + notes) if notes else ''}
Return ONLY JSON in this shape:\n{SCRIPT_SCHEMA}""", search=True))
        review = review_script(script, past)
        log.append({"round": rnd, "scores": review["scores"], "fixes": review.get("fixes", [])})
        s = review["scores"]
        if min(s.values()) >= PASS_EACH and sum(s.values()) / len(s) >= PASS_MEAN:
            script["review"] = log
            return script
        notes = "\n".join(f"- {f}" for f in review.get("fixes", []))
    return None


def review_script(script: dict, past: list) -> dict:
    titles = "\n".join(f"- {h['title']}" for h in past[-30:]) or "(none yet)"
    rubric = "\n".join(f"- {k}: {v}" for k, v in RUBRIC.items())
    return as_json(ask("reviewer", f"""You are an adversarial reviewer for a YouTube channel. Your job is to stop
weak, wrong or policy-risky videos. Be strict: an 8 means a professional editor would publish it as is.
Fact-check claims with web search; any false or unsourced claim caps accuracy at 5.
Rubric (score each 1-10):\n{rubric}\nPast titles:\n{titles}\nScript:\n{json.dumps(script)}
Return JSON: {{"scores": {{{', '.join(f'"{k}": 0' for k in RUBRIC)}}}, "fixes": ["specific change", ...],
"false_or_unsourced": ["..."]}}""", search=True))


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


def review_video(script: dict, sheet: Path, stats: dict) -> dict:
    return as_json(ask("reviewer", f"""Final check before upload. The image is a contact sheet of frames from the
finished video, in order. Stats: {json.dumps(stats)}. Title: {script['title']}.
Check: pictures match the topic, captions readable, nothing broken (black frames, wrong pictures, logos,
identifiable people), the mix is varied and not a slideshow of the same kind of shot.
Return JSON: {{"pass": true/false, "score": 1-10, "problems": ["..."]}}""", images=[sheet]))
