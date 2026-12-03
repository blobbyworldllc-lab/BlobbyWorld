"""Step 1: propose candidate "why/how" topics for the day (Gemini + Google Search grounding).

More candidates than needed (default 16) across rotating categories, weighted toward questions people really
search for and find surprising. Skips anything in channel/topics_done.json and near-duplicates. Every fact
comes with an authoritative source URL; factcheck.py later fetches each one and checks it in code.
"""

from __future__ import annotations

import datetime as dt
import json

import requests

from .common import CATEGORIES, is_near_duplicate, source_allowed

TOPIC_SCHEMA = {
    "type": "object", "required": ["topics"],
    "properties": {"topics": {"type": "array", "minItems": 1, "items": {
        "type": "object",
        "required": ["category", "subject", "question", "answer", "why_surprising", "place", "teaser_spoken",
                     "teaser_card", "facts"],
        "properties": {
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "subject": {"type": "string", "minLength": 2, "maxLength": 60},
            "question": {"type": "string", "minLength": 8, "maxLength": 90},
            "answer": {"type": "string", "minLength": 20, "maxLength": 400},
            "why_surprising": {"type": "string"},
            "search_appeal": {"type": "string"},
            "place": {"type": "object", "nullable": True, "required": ["name", "spoken"],
                      "properties": {"name": {"type": "string", "minLength": 2, "maxLength": 40},
                                     "spoken": {"type": "string", "minLength": 2, "maxLength": 60}}},
            "teaser_spoken": {"type": "string", "minLength": 6, "maxLength": 70},
            "teaser_card": {"type": "string", "minLength": 4, "maxLength": 46},
            "facts": {"type": "array", "minItems": 4, "maxItems": 10, "items": {
                "type": "object", "required": ["claim", "url"],
                "properties": {"claim": {"type": "string", "minLength": 10, "maxLength": 300},
                               "url": {"type": "string", "minLength": 12},
                               "url2": {"type": "string"}}}},
            "interest": {"type": "object", "properties": {
                "surprise": {"type": "integer"}, "curiosity_gap": {"type": "integer"},
                "visual_payoff": {"type": "integer"}, "click_pull": {"type": "integer"}}},
        }}}},
}

SYSTEM = """You are the topic researcher for "Gus Asks Why", a YouTube Shorts channel: a curious cartoon guy
asks one everyday "why" or "how" question and a smart, funny friend answers it in under a minute. Your answers
must be TRUE and checkable: every fact you give is backed by an authoritative page you actually found with
Google Search. You never invent URLs."""

PROMPT = """Today is {date}. Propose {n} candidate topics for today's Shorts.

What makes a great topic:
- ONE clear central question a curious 10-year-old or adult would ask out loud ("Why is the Golden Gate Bridge
  orange?", "How do Death Valley's rocks move by themselves?"). Not a list, not trivia soup.
- A genuinely surprising, satisfying answer that can be said in plain words in one or two sentences.
- Questions people actually type into search engines; weight toward things people often wonder about.
- Family-friendly; no politics, religion, tragedies, medical advice, brands or living people.
- Must be explainable with simple pictures: emoji-style icons, numbers, cause-and-effect chains, maps.

Categories (keys): {cats}.
Cover at least {min_cats} different categories; no category more than twice. Start with {first} and rotate.
If the topic is about one specific place on Earth, set "place": {{"name": short name as you'd put it in a title
(e.g. "Yellowstone", "Oregon", "Paris"), "spoken": how the narration names it (e.g. "Yellowstone",
"North Carolina's Outer Banks")}}; otherwise "place": null.

Already done on the channel (never repeat these subjects or near-variants of them):
{done}

For each topic give 5 to 8 short factual claims (one fact each, with any numbers exactly as the source
states them), and for each claim the URL of an authoritative page that states it. Allowed sources ONLY:
government and agency sites (.gov, e.g. NASA, NOAA, NPS, USGS, NIH), universities (.edu), museums, zoos and
aquariums, the Smithsonian, Britannica, official sites of the place itself, and peer-reviewed journals.
NEVER Wikipedia, blogs, content farms, news aggregators, YouTube, Reddit or social media. Use full https URLs
of the specific page (not a home page) exactly as found in your search results.

Also give:
- "subject": the main thing the Short is about, 1-4 words, the entity only (e.g. "Golden Gate Bridge",
  "flamingos", "Death Valley sailing stones"); a done subject may not come back with a new angle.
- "answer": the core answer in plain words (this is checked against the sources too).
- "why_surprising" and "search_appeal": one line each.
- "teaser_spoken": how the previous Short teases this one, starting "why" or "how", e.g. "why the Statue of
  Liberty is green" (no numbers).
- "teaser_card": the end-card text, UPPER CASE, two short lines separated by \\n, each at most 22 characters,
  e.g. "LIBERTY:\\nWHY GREEN?" (no numbers).

Answer with ONLY a JSON object: {{"topics": [{{"category", "subject", "question", "answer", "why_surprising",
"search_appeal", "place", "teaser_spoken", "teaser_card", "facts": [{{"claim", "url"}}]}}]}}."""


def category_rotation(date: dt.date) -> list[str]:
    keys = list(CATEGORIES)
    k = date.toordinal() % len(keys)
    return keys[k:] + keys[:k]


def resolve_grounding(chunks: list[dict], session: requests.Session | None = None, limit: int = 30) -> list[str]:
    """Grounding chunks point at Google redirect URLs; follow one hop to the real page and keep allowed ones."""
    s = session or requests.Session()
    out: list[str] = []
    for ch in chunks[:limit]:
        u = ch.get("uri") or ""
        try:
            r = s.head(u, allow_redirects=False, timeout=10)
            real = r.headers.get("location") or r.headers.get("Location") or ""
        except requests.RequestException:
            continue
        if real and source_allowed(real) and real not in out:
            out.append(real)
    return out


def _clean(t: dict) -> dict:
    t = dict(t)
    t["facts"] = [f for f in t["facts"] if source_allowed(f["url"].strip())]
    for f in t["facts"]:
        f["url"] = f["url"].strip()
        u2 = (f.get("url2") or "").strip()
        if u2 and source_allowed(u2):
            f["url2"] = u2
        else:
            f.pop("url2", None)
    card = t["teaser_card"].replace("\\n", "\n").upper().strip()
    t["teaser_card"] = card
    t["teaser_spoken"] = t["teaser_spoken"].strip().rstrip(".?!")
    return t


def filter_candidates(raw: list[dict], done: list[dict]) -> tuple[list[dict], list[dict]]:
    """Dedupe against done topics and within the batch; drop topics left with < 4 allowed-source facts or a
    malformed teaser card. Returns (kept, rejected-with-reason)."""
    kept, rejected = [], []
    for t in raw:
        t = _clean(t)
        dup = next((d for d in done + kept if is_near_duplicate(t, d)), None)
        if dup:
            rejected.append({"subject": t["subject"], "question": t["question"],
                             "reason": f"repeat of '{dup.get('subject')}'"})
            continue
        lines = t["teaser_card"].split("\n")
        if len(lines) > 2 or any(len(x) > 22 or not x for x in lines):
            rejected.append({"subject": t["subject"], "question": t["question"], "reason": "teaser card too long"})
            continue
        if len(t["facts"]) < 4:
            rejected.append({"subject": t["subject"], "question": t["question"],
                             "reason": "fewer than 4 facts with authoritative sources"})
            continue
        kept.append(t)
    return kept, rejected


INTEREST_NOTE = """
INTEREST METER (required for this batch): pick RARE, little-known facts that still answer a question people
already wonder about, the kind that makes a viewer say "wait, what?" in the first 2 seconds. For every topic add
"interest": {"surprise", "curiosity_gap", "visual_payoff", "click_pull"}, each 1-10, scored honestly:
surprise = how few people know the answer; curiosity_gap = how hard it is to swipe away after hearing the
question; visual_payoff = how clearly simple pictures can show the answer; click_pull = how strongly the title
alone makes someone tap. Only propose topics you'd score 8+ on all four.
For every claim give TWO independent sources from different websites: "url" and "url2" (both must state the
claim; an encyclopedia such as Britannica plus an official or .gov/.edu page is ideal)."""


def interest_total(t: dict) -> int:
    i = t.get("interest") or {}
    return sum(int(i.get(k) or 0) for k in ("surprise", "curiosity_gap", "visual_payoff", "click_pull"))


def propose(gem, done: list[dict], date: dt.date, n: int = 16, session=None, batch: int = 5,
            lessons: str = "", focus: str = "") -> dict:
    """Returns {"candidates": [...], "rejected": [...], "search_urls": [...]}; raises GeminiError on failure.
    Asks in small batches (a single 16-topic answer was slow enough to time out); each batch sees the topics
    already proposed so it doesn't repeat them."""
    rot = category_rotation(date)
    kept_all, rejected_all, grounding_all = [], [], []
    calls = 0
    while len(kept_all) < n and calls < -(-n // batch) + 2:
        k = min(batch, n - len(kept_all))
        seen = done + kept_all
        done_lines = "\n".join(f"- {d.get('subject')}: {d.get('question')}" for d in seen) or "- (none)"
        first = rot[calls % len(rot)]
        prompt = PROMPT.format(date=date.isoformat(), n=k,
                               cats=", ".join(f"{c} ({v})" for c, v in CATEGORIES.items()),
                               min_cats=min(len(CATEGORIES), k), first=first, done=done_lines)
        if lessons:                       # the self-fixer: what our public Shorts' numbers say works
            prompt += "\n\n" + lessons
        if focus:                         # an owner-requested theme for this batch, scored on the interest meter
            prompt += "\n\nTHEMES FOR THIS BATCH: " + focus + "\n" + INTEREST_NOTE
        try:
            obj, grounding = gem.generate_json(prompt, TOPIC_SCHEMA, system=SYSTEM, grounded=True, temperature=0.9,
                                               with_meta=True, drop_bad="topics")
        except Exception as e:
            if not kept_all:
                raise
            print(f"topics: stopping after {len(kept_all)} candidates: {str(e)[:160]}", flush=True)
            break
        calls += 1
        print(f"topics: batch {calls} gave {len(obj.get('topics', []))}", flush=True)
        kept, rejected = filter_candidates(obj["topics"], seen)
        kept_all += kept
        rejected_all += rejected
        grounding_all += grounding
    # keep the day's rotation: candidates in rotated category order, stable within a category
    rank = {c: i for i, c in enumerate(rot)}
    kept_all.sort(key=lambda t: rank[t["category"]])
    return {"candidates": kept_all, "rejected": rejected_all, "search_urls": resolve_grounding(grounding_all, session)}


def order(topics: list[dict], last_category: str | None = None) -> list[dict]:
    """Greedy order with no two neighbours from the same category (also vs yesterday's last Short). Topics
    that can't be placed without a repeat are left out."""
    rest, out, prev = list(topics), [], last_category
    while rest:
        nxt = next((t for t in rest if t["category"] != prev), None)
        if nxt is None:
            break
        out.append(nxt)
        rest.remove(nxt)
        prev = nxt["category"]
    return out


if __name__ == "__main__":     # manual: python -m daily.topics (needs GEMINI_API_KEY)
    from .common import load_done
    from .gemini import Gemini
    print(json.dumps(propose(Gemini(), load_done(), dt.date.today()), indent=1))
