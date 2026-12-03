"""Step 4: deterministic checks on a written script. Any problem = the topic fails (fail closed).

Checks: schema and types, allowed scene names and fields, on-screen text lengths and case, every number or year
in narration, title, description and on-screen text appears in a supported fact, rule 21 (place named early,
locator map present and sane, pin inside the highlighted state/country), opener right after the hook, hook in
two lines ending in the question, one gag, payoff last, estimated narration 30-58 s at ~2.6 words/s,
description format, sources authoritative and supported, no banned claims.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .common import (FOOTER, MAX_S, MIN_S, OPENER, THEMES, estimate_seconds, norm_text, numbers_in,
                     source_allowed)

GEO = Path(__file__).resolve().parents[1] / "data" / "geo.json"
STORY = {"g_labels", "g_stat", "g_compare", "g_chain", "g_myth", "g_timeline", "g_scale", "g_gag", "g_payoff"}
COMMON = {"painter", "lines", "hi", "cap_y", "lead", "tail", "min_dur", "nocap", "sea"}
REQUIRED = {
    "g_hook": {"emoji", "question"}, "g_labels": {"emoji", "labels"}, "g_stat": {"emoji", "value", "label"},
    "g_compare": {"left", "right", "verdict"}, "g_chain": {"steps"}, "g_myth": {"myth", "fact", "emoji"},
    "g_timeline": {"events"}, "g_scale": {"small", "big", "note"}, "g_gag": {"emoji", "stamp"},
    "g_payoff": {"emoji", "answer"},
}
OPTIONAL = {"g_stat": {"prefix", "suffix"}, "locator": {"locator", "map"}, "end": {"next"}}
SHORT, LONG = 22, 40
TOP_KEYS = {"id", "module", "title", "description", "tags", "sources", "place", "theme", "scenes"}
EXTRA_KEYS = {"narrator", "end_style"}      # set after writing: voice test, and "loop" (ends on the payoff)
BANNED = ("nobody knows", "no one knows", "scientists are baffled", "scientists can't explain", "proven fact",
          "100% proven", "wikipedia", "smash that", "like and subscribe", "link in bio", "http://", "https://",
          "www.")


@lru_cache(maxsize=1)
def geo() -> dict:
    return json.loads(GEO.read_text())


def _emojiish(cp: int) -> bool:
    return (unicodedata.category(chr(cp)) == "So" or 0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF
            or 0x2190 <= cp <= 0x2BFF or cp in (0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139, 0x3030, 0x303D))


def is_emoji(s) -> bool:
    """One emoji: a single pictograph, optionally with VS16 / skin tone, a flag (2 regional indicators), a
    keycap (digit + U+20E3) or a ZWJ sequence of those."""
    if not isinstance(s, str) or not s or len(s) > 12:
        return False
    for part in s.split("\u200d"):
        cps = [ord(c) for c in part if ord(c) != 0xFE0F and not 0x1F3FB <= ord(c) <= 0x1F3FF]
        if len(cps) == 2 and cps[1] == 0x20E3 and chr(cps[0]) in "#*0123456789":
            continue
        if len(cps) == 2 and all(0x1F1E6 <= c <= 0x1F1FF for c in cps):
            continue
        if len(cps) != 1 or not _emojiish(cps[0]):
            return False
    return True


def _txt(path: str, v, limit: int, probs: list, upper: bool = True):
    if not isinstance(v, str) or not v.strip():
        probs.append(f"{path}: missing text")
        return
    if len(v) > limit:
        probs.append(f"{path}: '{v}' is longer than {limit} characters")
    if upper and v != v.upper():
        probs.append(f"{path}: '{v}' must be UPPER CASE")


def _point_in_ring(lon, lat, ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _dist_to_ring(lon, lat, ring) -> float:
    best = 1e9
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0, min(1, ((lon - x1) * dx + (lat - y1) * dy) / ((dx * dx + dy * dy) or 1e-12)))
        best = min(best, math.hypot(lon - (x1 + t * dx), lat - (y1 + t * dy)))
    return best


def pin_in_region(lat, lon, states=(), countries=(), tol_deg: float = 0.6) -> bool:
    """Pin inside (or within ~tol of the coast of) one of the highlighted regions (coastal landmarks such as a
    strait or a lighthouse can sit just off the simplified outline)."""
    g = geo()
    for group, names in (("us_states", states), ("countries", countries)):
        for n in names:
            for ring in g[group].get(n, []):
                if _point_in_ring(lon, lat, ring) or _dist_to_ring(lon, lat, ring) <= tol_deg:
                    return True
    return False


def _in_view(lat, lon, view, cy: float = 0.4) -> bool:
    """geo.View maths: is (lat, lon) on the 1080x1920 frame for view (lat, lon, span)?"""
    vlat, vlon, span = view
    k = 1080 / span
    cl = math.cos(math.radians(max(-70, min(70, vlat))))
    x = 540 + (lon - vlon) * cl * k
    y = 1920 * cy - (lat - vlat) * k
    return 40 < x < 1040 and 60 < y < 1860


def check_locator(sc: dict, probs: list):
    m = sc.get("map")
    if not isinstance(m, dict):
        probs.append("locator: map block missing")
        return
    views = m.get("views")
    if not (isinstance(views, list) and len(views) >= 2 and all(
            isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) for v in views)):
        probs.append("locator: map.views must be 2-3 [lat, lon, span] views")
        return
    for v in views:
        if not (-85 <= v[0] <= 85 and -180 <= v[1] <= 180 and 0.2 <= v[2] <= 200):
            probs.append(f"locator: view {v} out of range")
    spans = [v[2] for v in views]
    if any(b >= a for a, b in zip(spans, spans[1:])):
        probs.append("locator: views must go from wide to close (span shrinking)")
    if spans[0] < 15:
        probs.append("locator: first view must be wide enough to recognise the country/state (span >= 15)")
    if spans[-1] > 15:
        probs.append("locator: last view must zoom in (span <= 15)")
    pin = m.get("pin")
    if not (isinstance(pin, list) and len(pin) == 2 and all(isinstance(x, (int, float)) for x in pin)
            and -85 <= pin[0] <= 85 and -180 <= pin[1] <= 180):
        probs.append("locator: pin must be [lat, lon]")
        return
    cy = m.get("cy", 0.4)
    if not _in_view(pin[0], pin[1], views[0], cy) or not _in_view(pin[0], pin[1], views[-1], cy):
        probs.append("locator: the pin is off-frame in the first or last view")
    _txt("locator.map.label", m.get("label"), SHORT, probs)
    _txt("locator.map.sub", m.get("sub"), 30, probs)
    states, countries = m.get("states") or [], m.get("countries") or []
    g = geo()
    for n in states:
        if n not in g["us_states"]:
            probs.append(f"locator: unknown US state '{n}'")
    for n in countries:
        if n not in g["countries"]:
            probs.append(f"locator: unknown country '{n}'")
    if not states and not countries:
        probs.append("locator: highlight the state(s) or country the place is in")
    elif not pin_in_region(pin[0], pin[1], states, countries):
        probs.append("locator: the pin is not inside the highlighted state/country")
    marks = m.get("marks")
    if not (isinstance(marks, list) and 1 <= len(marks) <= 3):
        probs.append("locator: needs 1-3 context marks (e.g. the nearest ocean)")
    else:
        for i, mk in enumerate(marks):
            if not (isinstance(mk, list) and len(mk) == 3 and isinstance(mk[1], (int, float))
                    and isinstance(mk[2], (int, float))):
                probs.append(f"locator: mark {i} must be [TEXT, lat, lon]")
            else:
                _txt(f"locator.marks[{i}]", mk[0], SHORT, probs)


def screen_texts(sc: dict) -> list[str]:
    """Every on-screen text of a scene (for the number check)."""
    out = []
    for k in ("question", "label", "verdict", "myth", "fact", "note", "stamp", "answer", "prefix", "suffix", "next"):
        if isinstance(sc.get(k), str):
            out.append(sc[k])
    out += [x for x in sc.get("labels", []) if isinstance(x, str)]
    for k in ("left", "right", "small", "big"):
        if isinstance(sc.get(k), dict):
            out.append(str(sc[k].get("label", "")))
    for k in ("steps", "events"):
        for e in sc.get(k, []) or []:
            if isinstance(e, dict):
                out += [str(e.get("label", "")), str(e.get("year", ""))]
    if isinstance(sc.get("value"), (int, float)) and not isinstance(sc.get("value"), bool):
        out.append(repr(sc["value"]).rstrip("0").rstrip(".") if isinstance(sc["value"], float) else str(sc["value"]))
    m = sc.get("map")
    if isinstance(m, dict):
        out += [str(m.get("label", "")), str(m.get("sub", ""))]
        out += [str(mk[0]) for mk in m.get("marks", []) if isinstance(mk, list) and mk]
    return out


def fact_numbers(facts) -> set[float]:
    out: set[float] = set()
    for f in facts or []:
        out |= numbers_in(f.get("claim", "")) | numbers_in(f.get("quote", ""))
    return out


def _fmt(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else str(n)


def check_scene(i: int, sc: dict, probs: list):
    p = sc.get("painter")
    where = f"scene {i} ({p})"
    allowed = COMMON | REQUIRED.get(p, set()) | OPTIONAL.get(p, set())
    extra = set(sc) - allowed
    if extra:
        probs.append(f"{where}: unexpected fields {sorted(extra)}")
    for k in REQUIRED.get(p, set()):
        if k not in sc:
            probs.append(f"{where}: missing field '{k}'")
    lines = sc.get("lines")
    if not (isinstance(lines, list) and 1 <= len(lines) <= 4 and all(isinstance(x, str) and x.strip() for x in lines)):
        probs.append(f"{where}: needs 1-4 spoken lines")
        lines = []
    for ln in lines:
        if len(ln) > 120:
            probs.append(f"{where}: line too long ({len(ln)} chars)")
    words = set(re.findall(r"[a-z0-9']+", " ".join(lines).lower()))
    hi = sc.get("hi", [])
    if not isinstance(hi, list) or any(not isinstance(h, str) or h.lower() not in words for h in hi):
        probs.append(f"{where}: highlighted words must appear in the scene's lines")
    for k in ("emoji",):
        if k in sc and not is_emoji(sc[k]):
            probs.append(f"{where}: '{sc[k]}' is not one emoji")
    for k in ("question", "label", "verdict", "stamp"):
        if k in sc:
            _txt(f"{where}.{k}", sc[k], SHORT, probs)
    for k in ("myth", "fact", "note", "answer"):
        if k in sc:
            _txt(f"{where}.{k}", sc[k], LONG, probs)
    for k in ("prefix", "suffix"):
        if k in sc and (not isinstance(sc[k], str) or len(sc[k]) > 8):
            probs.append(f"{where}.{k}: at most 8 characters")
    if "value" in sc and (not isinstance(sc["value"], (int, float)) or isinstance(sc["value"], bool)):
        probs.append(f"{where}.value: must be a number")
    if "labels" in sc:
        if not (isinstance(sc["labels"], list) and 2 <= len(sc["labels"]) <= 3):
            probs.append(f"{where}: labels must be 2-3 items")
        else:
            for j, x in enumerate(sc["labels"]):
                _txt(f"{where}.labels[{j}]", x, SHORT, probs)
    for k in ("left", "right", "small", "big"):
        if k in sc:
            v = sc[k]
            if not isinstance(v, dict) or not is_emoji(v.get("emoji")):
                probs.append(f"{where}.{k}: needs one emoji and a label")
            else:
                _txt(f"{where}.{k}.label", v.get("label"), SHORT, probs)
    for k, lo, hi_n in (("steps", 2, 4), ("events", 2, 4)):
        if k in sc:
            v = sc[k]
            if not (isinstance(v, list) and lo <= len(v) <= hi_n):
                probs.append(f"{where}.{k}: must be {lo}-{hi_n} items")
                continue
            for j, e in enumerate(v):
                if not isinstance(e, dict) or not is_emoji(e.get("emoji")):
                    probs.append(f"{where}.{k}[{j}]: needs one emoji")
                    continue
                _txt(f"{where}.{k}[{j}].label", e.get("label"), SHORT, probs)
                if k == "events" and not (isinstance(e.get("year"), str) and e["year"].strip()
                                          and len(e["year"]) <= 12):
                    probs.append(f"{where}.events[{j}].year: missing")
    if "cap_y" in sc and not (isinstance(sc["cap_y"], (int, float)) and 0.08 <= sc["cap_y"] <= 0.80):
        probs.append(f"{where}.cap_y out of range")


def lint(script: dict, facts: list[dict], next_facts: list[dict] | None = None) -> list[str]:
    probs: list[str] = []
    if not isinstance(script, dict):
        return ["script is not an object"]
    extra = set(script) - TOP_KEYS - EXTRA_KEYS
    if extra:
        probs.append(f"unexpected top-level keys {sorted(extra)}")
    for k in TOP_KEYS:
        if k not in script:
            probs.append(f"missing top-level '{k}'")
    if probs:
        return probs
    if not (isinstance(script["id"], str) and re.fullmatch(r"[a-z0-9_]{3,40}", script["id"])):
        probs.append("id must be lower-case letters, digits and _")
    if script["module"] != "generic":
        probs.append('module must be "generic"')
    title = script["title"]
    if not (isinstance(title, str) and 10 <= len(title) <= 70):
        probs.append("title must be 10-70 characters")
        title = str(title)
    if script["theme"] not in THEMES:
        probs.append(f"theme must be one of {THEMES}")
    tags = script["tags"]
    if not (isinstance(tags, list) and 3 <= len(tags) <= 15 and all(isinstance(t, str) and t == t.lower()
                                                                    and len(t) <= 30 for t in tags)):
        probs.append("tags: 3-15 lower-case tags")
    fact_urls = {f["url"] for f in facts}
    srcs = script["sources"]
    if not (isinstance(srcs, list) and srcs):
        probs.append("sources: at least one")
        srcs = []
    for u in srcs:
        if not source_allowed(u):
            probs.append(f"source not authoritative: {u}")
        if u not in fact_urls:
            probs.append(f"source is not one of the supported facts' pages: {u}")

    scenes = script["scenes"]
    if not (isinstance(scenes, list) and len(scenes) >= 7 and all(isinstance(s, dict) for s in scenes)):
        return probs + ["scenes: need a list of at least 7 scenes"]
    for i, sc in enumerate(scenes):
        p = sc.get("painter")
        if p not in STORY | {"g_hook", "opener", "locator", "end"}:
            probs.append(f"scene {i}: unknown painter '{p}'")
            continue
        if p != "opener":
            check_scene(i, sc, probs)

    # structure: hook, opener, [locator], story..., payoff, end
    if scenes[0].get("painter") != "g_hook":
        probs.append("scene 0 must be the hook (g_hook)")
    else:
        hl = scenes[0].get("lines", [])
        if len(hl) != 2 or not str(hl[-1]).rstrip().endswith("?"):
            probs.append("hook: exactly 2 lines, the second ending with the question mark")
    if scenes[1] != OPENER:
        probs.append("scene 1 must be the channel opener, exactly as in the hand-made scripts")
    if sum(1 for s in scenes if s.get("painter") == "opener") != 1:
        probs.append("exactly one channel opener")
    loop = script.get("end_style") == "loop"
    end = scenes[-1]
    if loop:
        if end.get("painter") != "g_payoff":
            probs.append("a loop Short ends on the payoff, with no end card")
    elif end.get("painter") != "end":
        probs.append("last scene must be the end card")
    else:
        nxt = end.get("next")
        if not (isinstance(nxt, str) and 1 <= len(nxt.split("\n")) <= 2
                and all(0 < len(x) <= SHORT for x in nxt.split("\n")) and nxt == nxt.upper()):
            probs.append("end card 'next': 1-2 UPPER CASE lines of at most 22 characters")
    story = [s for s in (scenes[2:] if loop else scenes[2:-1]) if s.get("painter") != "locator"]
    if any(s.get("painter") == "locator" for s in scenes[4:]):
        probs.append("the locator map must come right after the opener")
    if not 4 <= len(story) <= 9:
        probs.append(f"story needs 4-9 scenes (has {len(story)})")
    if sum(1 for s in story if s.get("painter") == "g_gag") != 1:
        probs.append("exactly one gag scene (g_gag)")
    if story and story[-1].get("painter") != "g_payoff":
        probs.append("the last story scene must be the payoff (g_payoff)")
    if any(s.get("painter") in ("g_hook", "opener", "end") for s in story):
        probs.append("hook, opener and end card appear only once, in place")
    for a, b in zip(story, story[1:]):
        if a.get("painter") == b.get("painter"):
            probs.append(f"two {a.get('painter')} scenes in a row")

    # rule 21
    place = script["place"]
    locs = [i for i, s in enumerate(scenes) if s.get("painter") == "locator"]
    if place is None:
        if locs:
            probs.append("locator map but place is null")
    elif not (isinstance(place, dict) and isinstance(place.get("name"), str) and isinstance(place.get("spoken"), str)
              and place["name"].strip() and place["spoken"].strip()):
        probs.append('place must be null or {"name", "spoken"}')
    else:
        early = " ".join(" ".join(s.get("lines", [])) for s in [scenes[0]] + scenes[2:3]).lower()
        if place["spoken"].lower() not in early:
            probs.append(f"rule 21: say '{place['spoken']}' in the hook or the first scene after the opener")
        if not locs or locs[0] != 2:
            probs.append("rule 21: the locator map must be the first scene after the opener")
        else:
            check_locator(scenes[locs[0]], probs)
        if place["name"].lower() not in title.lower():
            probs.append(f"rule 21: the title must name '{place['name']}'")

    # numbers: everything said or shown must be in a supported fact (end card: in the next topic's facts)
    known = fact_numbers(facts)
    nxt_known = fact_numbers(next_facts) if next_facts is not None else set()
    desc = script["description"] if isinstance(script["description"], str) else ""
    paras = desc.split("\n\n")
    checks = [("title", title)] + ([("description", paras[0])] if paras else [])
    for i, sc in enumerate(scenes):
        if sc.get("painter") in ("opener", "end"):
            continue
        for ln in sc.get("lines", []):
            checks.append((f"scene {i} narration", ln))
        for t in screen_texts(sc):
            checks.append((f"scene {i} on-screen text", t))
    for where, text in checks:
        for n in sorted(numbers_in(str(text)) - known):
            probs.append(f"{where}: the number {_fmt(n)} is not in any supported fact")
    if end.get("painter") == "end":
        for t in end.get("lines", []) + [str(end.get("next", ""))]:
            for n in sorted(numbers_in(t) - nxt_known):
                probs.append(f"end card: the number {_fmt(n)} is not in the next topic's facts")

    # length
    est = estimate_seconds(script)
    if not MIN_S <= est <= MAX_S:
        probs.append(f"narration is about {est:.0f} s; it must be {MIN_S:.0f}-{MAX_S:.0f} s (~2.6 words/s)")

    # description format: answer / Sources: ... / footer
    if len(paras) != 3:
        probs.append("description: answer paragraph, 'Sources: ...' paragraph, footer paragraph")
    else:
        if len(paras[0].strip()) < 60 or "sources:" in paras[0].lower():
            probs.append("description: first paragraph must answer the question in plain sentences")
        if not (paras[1].startswith("Sources: ") and paras[1].endswith(".") and len(paras[1]) > 15):
            probs.append("description: second paragraph must be 'Sources: <publishers and pages>.'")
        if paras[2] != FOOTER:
            probs.append(f"description: last paragraph must be exactly '{FOOTER}'")

    # banned phrases anywhere a viewer reads or hears
    spoken = " ".join(" ".join(s.get("lines", [])) for s in scenes)
    blob = norm_text(" ".join([title, paras[0] if paras else "", spoken]))
    for b in BANNED:
        if b in blob:
            probs.append(f"banned phrase: '{b}'")
    try:                                   # rule 23: every on-screen text is said in its own scene
        import sync
        probs += sync.script_problems(script)
    except Exception as e:                 # pragma: no cover - fail closed
        probs.append(f"rule 23 check could not run: {e}")
    return probs
