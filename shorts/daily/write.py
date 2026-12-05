"""Step 3: Gemini writes the Short from ONLY the supported facts; code assembles the fixed parts.

Gemini writes the creative parts (hook, story scenes, gag, payoff, locator lines and map, title, answer
paragraph, source names, tags). Code adds what must never vary: the channel opener right after the hook
(exactly as in the hand-made scripts), the place block, the end scene teasing the next topic, the description
format with the Twemoji credit, and the source URLs (the supported ones only). lint.py then checks it all;
one repair round lets Gemini fix the listed problems.
"""

from __future__ import annotations

import copy
import json
import re

from .common import FOOTER, OPENER, THEMES, tokens

STORY_PAINTERS = ["g_labels", "g_stat", "g_compare", "g_chain", "g_myth", "g_timeline", "g_scale", "g_gag",
                  "g_payoff"]

# fields each painter takes (beyond painter/lines/hi); text fields that show on screen are upper-cased
FIELDS = {
    "g_hook": ["emoji", "question"],
    "g_labels": ["emoji", "labels"],
    "g_stat": ["emoji", "value", "prefix", "suffix", "label"],
    "g_compare": ["left", "right", "verdict"],
    "g_chain": ["steps"],
    "g_myth": ["myth", "fact", "emoji"],
    "g_timeline": ["events"],
    "g_scale": ["small", "big", "note"],
    "g_gag": ["emoji", "stamp"],
    "g_payoff": ["emoji", "answer"],
}

_PAIR = {"type": "object", "required": ["emoji", "label"],
         "properties": {"emoji": {"type": "string"}, "label": {"type": "string"}}}
_LINES = {"type": "array", "minItems": 1, "maxItems": 4, "items": {"type": "string"}}
_HI = {"type": "array", "maxItems": 5, "items": {"type": "string"}}

DRAFT_SCHEMA = {
    "type": "object",
    "required": ["title", "theme", "answer_paragraph", "source_names", "tags", "hook", "locator", "scenes"],
    "properties": {
        "title": {"type": "string", "minLength": 10, "maxLength": 70},
        "theme": {"type": "string", "enum": THEMES},
        "answer_paragraph": {"type": "string", "minLength": 60, "maxLength": 700},
        "source_names": {"type": "string", "minLength": 10, "maxLength": 500},
        "tags": {"type": "array", "minItems": 4, "maxItems": 12, "items": {"type": "string"}},
        "hook": {"type": "object", "required": ["emoji", "question", "lines", "hi"],
                 "properties": {"emoji": {"type": "string"}, "question": {"type": "string"},
                                "lines": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}},
                                "hi": _HI}},
        "locator": {"type": "object", "nullable": True, "required": ["lines", "hi", "map"], "properties": {
            "lines": _LINES, "hi": _HI,
            "map": {"type": "object", "required": ["views", "pin", "label", "sub", "marks"], "properties": {
                "views": {"type": "array", "minItems": 2, "maxItems": 3, "items": {
                    "type": "object", "required": ["lat", "lon", "span"],
                    "properties": {"lat": {"type": "number"}, "lon": {"type": "number"},
                                   "span": {"type": "number"}}}},
                "states": {"type": "array", "items": {"type": "string"}},
                "countries": {"type": "array", "items": {"type": "string"}},
                "pin": {"type": "object", "required": ["lat", "lon"],
                        "properties": {"lat": {"type": "number"}, "lon": {"type": "number"}}},
                "label": {"type": "string"}, "sub": {"type": "string"},
                "marks": {"type": "array", "minItems": 1, "maxItems": 3, "items": {
                    "type": "object", "required": ["text", "lat", "lon"],
                    "properties": {"text": {"type": "string"}, "lat": {"type": "number"},
                                   "lon": {"type": "number"}}}}}}}},
        "scenes": {"type": "array", "minItems": 4, "maxItems": 9, "items": {
            "type": "object", "required": ["painter", "lines", "hi"],
            "properties": {
                "painter": {"type": "string", "enum": STORY_PAINTERS}, "lines": _LINES, "hi": _HI,
                "emoji": {"type": "string"}, "labels": {"type": "array", "items": {"type": "string"}},
                "value": {"type": "number"}, "prefix": {"type": "string"}, "suffix": {"type": "string"},
                "label": {"type": "string"}, "left": _PAIR, "right": _PAIR, "verdict": {"type": "string"},
                "steps": {"type": "array", "items": _PAIR}, "myth": {"type": "string"}, "fact": {"type": "string"},
                "events": {"type": "array", "items": {"type": "object", "required": ["year", "emoji", "label"],
                                                      "properties": {"year": {"type": "string"},
                                                                     "emoji": {"type": "string"},
                                                                     "label": {"type": "string"}}}},
                "small": _PAIR, "big": _PAIR, "note": {"type": "string"}, "stamp": {"type": "string"},
                "answer": {"type": "string"}}}},
    },
}

SYSTEM = """You write YouTube Shorts for "Gus Asks Why": informal, fun, like a smart friend talking to "you".
Light humour that earns a smirk; never sloppy with facts. Every factual statement you write (numbers, dates,
names, causes) must come from the SUPPORTED FACTS list you are given, and nothing else. A joke may be made up,
but it must be obviously a joke and never state false science or a false fact."""

STYLE_EXAMPLE = """Example of the voice (a hand-made Short; lines only):
HOOK: "Rocks don't have legs." / "So how did this one in Death Valley slide across the desert?"
LOCATOR: "It's a dry lakebed called Racetrack Playa, in California."
"Some of these rocks weigh up to seven hundred pounds." / "How they move has been a mystery since the 1940s."
"Here's the trick. On rare winters, rain makes a pond just a few inches deep." /
"At night it freezes into ice thinner than a window pane."
"When the sun comes out, it cracks the ice into big floating sheets." / "A gentle breeze pushes them," /
"and they bulldoze the rocks across the slick mud."
GAG: "So no, there's no gold in the bridge." / "I checked."
WRAP: "Not monster winds. Thin ice, a light breeze, and patience." / "Just please don't move the rocks."
Title: "How do Death Valley's rocks move by themselves?"
Description first paragraph: "On Racetrack Playa in Death Valley National Park, California, rain in some rare
winters makes a shallow pond that freezes into thin ice; when the sun breaks it up, a light breeze pushes the
floating ice panels, and they shove the rocks across the slick mud. Scientists saw and recorded it for the first
time in December 2013."
Source names: "National Park Service (Death Valley: Racetrack Playa and the sailing stones news release), Norris
et al. 2014 in PLOS ONE, and Scripps Institution of Oceanography."
Locator map example (San Francisco): views [{lat 38.0, lon -104.0, span 42}, {lat 37.6, lon -122.6, span 4.0}],
states ["California"], pin {lat 37.8199, lon -122.4783}, label "GOLDEN GATE", sub "SAN FRANCISCO, CALIFORNIA",
marks [{text "PACIFIC", lat 35.8, lon -124.5}]."""

PROMPT = """Write today's Short.

QUESTION: {question}
CORE ANSWER: {answer}
CATEGORY: {category}
PLACE: {place}

SUPPORTED FACTS (the only facts you may state; numbers exactly as written here, digits or words):
{facts}

SOURCE PAGES (for "source_names": name each publisher and page in plain words, no URLs):
{urls}

{style}

Rules:
- Hook: exactly 2 short spoken lines; the second line ENDS with the central question (ends with "?"). Grab
  attention in the first 2 seconds. {place_hook}
- hook.question: the on-screen question, UPPER CASE, at most 22 characters (e.g. "WHY ORANGE?").
{locator_rule}
- Then 4 to 8 story scenes, one idea each, every scene making the viewer want the next. Exactly ONE "g_gag"
  scene (a light Gus gag, obviously a joke) somewhere in the middle, and the LAST story scene is "g_payoff":
  the answer in plain words (answer at most 40 characters, upper case). Never the same painter twice in a row.
- Scene types and their fields:
  g_labels {{emoji, labels: 2-3 labels}}; g_stat {{emoji, value: a number from the facts, prefix, suffix,
  label}}; g_compare {{left {{emoji,label}}, right {{emoji,label}}, verdict}}; g_chain {{steps: 2-4
  {{emoji,label}}, cause -> effect}}; g_myth {{myth, fact, emoji}}; g_timeline {{events: 2-4 {{year, emoji,
  label}}}}; g_scale {{small {{emoji,label}}, big {{emoji,label}}, note}}; g_gag {{emoji, stamp}};
  g_payoff {{emoji, answer}}.
- Every on-screen text (hook question, labels, value, verdict, steps, myth, fact, years, stamp, answer) must
  use a word or the number that its OWN scene's lines say out loud: it appears on screen only when that word is
  spoken, so say it early in the scene. A text whose word is never said in its scene fails the check.
- Every on-screen text is UPPER CASE: labels, verdict, stamp at most 22 characters; myth, fact, note, answer at
  most 40. Every emoji is exactly ONE standard emoji character.
- Each scene has 1-3 spoken lines (each under 110 characters), and "hi": 1-4 key words that appear in those lines.
- Whole narration (hook + story, excluding the channel opener and the end card) between 75 and 135 words.
  Short sentences. Talk to "you". Say numbers the way the facts say them.
- Do NOT write the channel opener or the end card; code adds them.
- title: at most 70 characters, a natural question{place_title}.
- answer_paragraph: 2-3 plain sentences answering the question, only supported facts (description text).
- tags: 5-10 lower-case search tags.
- theme: one of {themes}.
- Make it distinct: its own hook, its own gag, nothing generic or reused.
- Binge flow and Gus's running gag: the FIRST story scene opens with Gus confidently blurting one wrong guess
  that is obviously silly (e.g. "Easy. Pirates." / "Nope."), then the real answer path. Keep exactly one light,
  kid-safe joke beyond that (the g_gag scene). Jokes never bend a fact.
- Every scene must pull the viewer into the next one (a small open question or "but here's the weird part").
- The Short must stand fully on its own: never say "part 1", "part 2", "last time" or "in the next video".
Answer with JSON only."""

REPAIR = """Your draft below failed these checks. Fix every problem and return the whole corrected draft as JSON
(same structure). Keep everything else as good as it is. Use only the supported facts.

PROBLEMS:
{problems}

DRAFT:
{draft}"""


def _place_text(topic: dict) -> str:
    p = topic.get("place")
    return "none (not about one place)" if not p else f'{p["name"]} (say it as "{p["spoken"]}")'


def build_prompt(topic: dict, facts: list[dict]) -> str:
    p = topic.get("place")
    fact_lines = "\n".join(f"- {f['claim']}  [source says: \"{f['quote']}\"]" for f in facts)
    urls = "\n".join(sorted({f["url"] for f in facts}))
    if p:
        place_hook = f'Name the place ("{p["spoken"]}") in the hook if it fits naturally.'
        locator_rule = (f'- "locator": REQUIRED. One spoken line saying plainly where it is (state or country, '
                        f'and a landmark like an ocean), naming "{p["spoken"]}" if the hook did not. The map: '
                        'views from wide (the whole country or region, span 30-60) to close (span 2-12), the '
                        'states (US state names) or countries (English names) to highlight, the pin at the exact '
                        'place, label (UPPER CASE, at most 22 chars), sub (UPPER CASE, e.g. "CITY, STATE", at most '
                        '30 chars) and 1-2 context marks such as the nearest ocean (UPPER CASE).')
        place_title = f' that names "{p["name"]}"'
    else:
        place_hook, locator_rule, place_title = "", '- "locator": null (this topic is not about one place).', ""
    return PROMPT.format(question=topic["question"], answer=topic["answer"], category=topic["category"],
                         place=_place_text(topic), facts=fact_lines, urls=urls, style=STYLE_EXAMPLE,
                         place_hook=place_hook, locator_rule=locator_rule, place_title=place_title,
                         themes=", ".join(THEMES))


# ------------------------------------------------------------------ assembly (code, deterministic)

def _up(s):
    return str(s).strip().upper() if isinstance(s, str) else s


def _hi(hi, lines) -> list[str]:
    words = set(re.findall(r"[a-z0-9']+", " ".join(lines).lower()))
    out = []
    for h in hi or []:
        h = str(h).lower().strip(" .,!?\"'")
        if h and h in words and h not in out:
            out.append(h)
    return out[:5]


def _scene(raw: dict) -> dict:
    painter = raw["painter"]
    sc = {"painter": painter}
    for k in FIELDS.get(painter, []):
        if k not in raw:
            continue
        v = copy.deepcopy(raw[k])
        if k in ("label", "verdict", "stamp", "myth", "fact", "note", "answer", "question", "prefix", "suffix"):
            v = _up(v)
        elif k == "labels":
            v = [_up(x) for x in v]
        elif k in ("left", "right", "small", "big"):
            v = {"emoji": v.get("emoji", ""), "label": _up(v.get("label", ""))}
        elif k in ("steps", "events"):
            v = [dict(e, label=_up(e.get("label", ""))) for e in v]
            if k == "events":
                v = [dict(e, year=str(e.get("year", "")).strip()) for e in v]
        elif k == "emoji":
            v = str(v).strip()
        elif k == "value" and isinstance(v, float) and v.is_integer():
            v = int(v)
        sc[k] = v
    sc["lines"] = [str(x).strip() for x in raw["lines"]]
    sc["hi"] = _hi(raw.get("hi"), sc["lines"])
    return sc


def end_scene(next_topic: dict | None) -> dict:
    if next_topic:
        line = f"Follow. Next up: {next_topic['teaser_spoken']}."
        hi = ["follow"] + [w for w in re.findall(r"[a-z']+", next_topic["teaser_spoken"].lower())
                           if w in tokens(next_topic["teaser_spoken"])][:2]
        return {"painter": "end", "cap_y": 0.66, "hi": hi, "lines": [line], "next": next_topic["teaser_card"]}
    return {"painter": "end", "cap_y": 0.66, "hi": ["follow", "every", "day"],
            "lines": ["Follow for a new why every day."], "next": "A NEW WHY:\nEVERY DAY"}


def assemble(draft: dict, topic: dict, facts: list[dict], sid: str, next_topic: dict | None) -> dict:
    hook = dict(_scene({"painter": "g_hook", **draft["hook"]}))
    scenes = [hook, copy.deepcopy(OPENER)]
    loc = draft.get("locator")
    if loc:
        m = loc["map"]
        mp = {"views": [[v["lat"], v["lon"], v["span"]] for v in m["views"]],
              "pin": [m["pin"]["lat"], m["pin"]["lon"]], "label": _up(m["label"]), "sub": _up(m["sub"]),
              "pin_at": 0.6, "cy": 0.4, "marks": [[_up(k["text"]), k["lat"], k["lon"]] for k in m["marks"]]}
        if m.get("states"):
            mp["states"] = list(m["states"])
        else:
            mp["us_lines"] = False                  # no US state lines on a map outside the US
        if m.get("countries"):
            mp["countries"] = list(m["countries"])
            if len(m["countries"]) == 1:
                mp["focus"] = m["countries"][0]
        lines = [str(x).strip() for x in loc["lines"]]
        scenes.append({"painter": "locator", "locator": True, "cap_y": 0.74, "min_dur": 4.2,
                       "hi": _hi(loc.get("hi"), lines), "lines": lines, "map": mp})
    scenes += [_scene(s) for s in draft["scenes"]]
    scenes.append(end_scene(next_topic))
    src_names = draft["source_names"].strip()
    if src_names.lower().startswith("sources:"):
        src_names = src_names[8:].strip()
    if not src_names.endswith("."):
        src_names += "."
    urls = []
    for f in facts:
        if f["url"] not in urls:
            urls.append(f["url"])
    tags = []
    for t in list(draft["tags"]) + ["why", "shorts"]:
        t = str(t).strip().lower().lstrip("#")
        if t and t not in tags and len(t) <= 30:
            tags.append(t)
    place = topic.get("place")
    return {
        "id": sid, "module": "generic", "title": draft["title"].strip(),
        "description": f"{draft['answer_paragraph'].strip()}\n\nSources: {src_names}\n\n{FOOTER}",
        "tags": tags[:15], "sources": urls,
        "place": {"name": place["name"], "spoken": place["spoken"]} if place else None,
        "theme": draft["theme"], "scenes": scenes,
    }


def relink_end(script: dict, next_topic: dict | None) -> dict:
    s = copy.deepcopy(script)
    s["scenes"][-1] = end_scene(next_topic)
    return s


def write(gem, topic: dict, facts: list[dict], sid: str, next_topic: dict | None, lint_fn,
          next_facts: list[dict] | None = None) -> tuple[dict, list[str], dict]:
    """Draft -> assemble -> lint; one repair round on problems. Returns (script, problems, draft).
    GeminiError propagates (the caller drops the topic)."""
    draft = gem.generate_json(build_prompt(topic, facts), DRAFT_SCHEMA, system=SYSTEM, temperature=0.8)
    script = assemble(draft, topic, facts, sid, next_topic)
    problems = lint_fn(script, facts, next_facts)
    if problems:
        fixed = gem.generate_json(
            build_prompt(topic, facts) + "\n\n" + REPAIR.format(problems="\n".join(f"- {p}" for p in problems),
                                                                draft=json.dumps(draft, ensure_ascii=False)),
            DRAFT_SCHEMA, system=SYSTEM, temperature=0.4)
        draft = fixed
        script = assemble(draft, topic, facts, sid, next_topic)
        problems = lint_fn(script, facts, next_facts)
    return script, problems, draft


EDITOR_NOTES = """A rival story editor rated your draft below the bar. Rewrite it to fix every note, make the hook
stop the scroll in 2 seconds and every beat pull into the next. Use only the supported facts. Return the whole
draft as JSON (same structure).

EDITOR'S NOTES:
{notes}

DRAFT:
{draft}"""


def revise(gem, topic: dict, facts: list[dict], draft: dict, notes: list[str], sid: str, next_topic: dict | None,
           lint_fn, next_facts: list[dict] | None = None) -> tuple[dict, list[str], dict]:
    """One rewrite on the editor's notes (daily/debate.py), then lint. Returns (script, problems, draft)."""
    new = gem.generate_json(build_prompt(topic, facts) + "\n\n" + EDITOR_NOTES.format(
        notes="\n".join(f"- {n}" for n in notes), draft=json.dumps(draft, ensure_ascii=False)),
        DRAFT_SCHEMA, system=SYSTEM, temperature=0.6)
    script = assemble(new, topic, facts, sid, next_topic)
    return script, lint_fn(script, facts, next_facts), new
