"""Unit tests for the daily Shorts pipeline (shorts/daily). No network: Gemini, web pages and YouTube are fakes.

Run: python -m pytest tests/test_daily.py -q
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace


import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shorts"))

from daily import common, factcheck, lint, review, run_daily, topics, write  # noqa: E402
from daily.gemini import Gemini, GeminiError, extract_json, validate  # noqa: E402
import schedule_publish as sp  # noqa: E402


class PassEditor:
    """Rival editor stub (daily/debate.py) that passes every script."""
    def generate_json(self, *a, **k):
        return {"scores": {c: 10 for c in ("hook", "curiosity", "clarity", "payoff", "accuracy", "originality")},
                "must_fix": [], "verdict": "ship"}


UTC = dt.timezone.utc

@pytest.fixture(autouse=True)

def _no_owner_batch_settings(monkeypatch, tmp_path):
    """channel/batch_settings.json is a one-off owner batch file; tests run as a normal daily run."""
    from daily import run_daily
    monkeypatch.setattr(run_daily, "SETTINGS_FILE", tmp_path / "no_settings.json")
    monkeypatch.delenv("DAILY_TWO_SOURCES", raising=False)


# ------------------------------------------------------------------ fixtures

PAGE_URL = "https://www.nps.gov/deva/learn/news/racetrack-test.htm"
PAGE_TEXT = """Racetrack Playa is a dry lakebed in Death Valley National Park, California.
Some of the rocks on the playa weigh up to 700 pounds.
In winter, rain can form a shallow pond only a few inches deep, which freezes into thin sheets of ice at night.
When the ice breaks up in the sun, light winds push the floating ice panels, and the ice pushes the rocks across the mud.
Thin sheets of ice pushed by light wind move the rocks across Racetrack Playa.
Scientists first saw the rocks move in December 2013, when more than 60 rocks moved in a single event.
Visitors are asked never to move or take the rocks."""
PAGE2_URL = "https://www.usda.gov/onions-test"
PAGE2_TEXT = """Cutting an onion breaks its cells and releases enzymes that make a gas called syn-propanethial-S-oxide.
The gas reaches your eyes and irritates them, so your eyes make tears to wash it away.
Chilling an onion for 30 minutes before cutting slows the reaction.
A sharp knife crushes fewer cells than a dull one, so it releases less of the gas.
Onions store sulfur compounds they take up from the soil.
The tear gas from onions is made within about 30 seconds of cutting."""

STONES = {"category": "nature", "subject": "Racetrack sailing rocks", "question": "How do Death Valley's rocks move?",
          "answer": "Thin sheets of ice pushed by light wind move the rocks across Racetrack Playa.",
          "why_surprising": "rocks sliding alone", "search_appeal": "popular",
          "place": {"name": "Death Valley", "spoken": "Death Valley"},
          "teaser_spoken": "how Death Valley's rocks move by themselves", "teaser_card": "DEATH VALLEY:\nMOVING ROCKS?",
          "facts": [{"claim": "Racetrack Playa is a dry lakebed in Death Valley National Park, California.", "url": PAGE_URL},
                    {"claim": "Some rocks weigh up to 700 pounds.", "url": PAGE_URL},
                    {"claim": "Rain can form a pond only a few inches deep that freezes into thin ice.", "url": PAGE_URL},
                    {"claim": "Scientists first saw the rocks move in December 2013.", "url": PAGE_URL},
                    {"claim": "More than 60 rocks moved in a single event.", "url": PAGE_URL}]}
ONIONS = {"category": "food", "subject": "onion tears", "question": "Why do onions make you cry?",
          "answer": "Cutting an onion releases a gas that irritates your eyes, so they make tears.",
          "why_surprising": "chemistry", "search_appeal": "everyone cuts onions", "place": None,
          "teaser_spoken": "why onions make you cry", "teaser_card": "ONIONS:\nWHY TEARS?",
          "facts": [{"claim": "Cutting an onion breaks its cells and releases enzymes that make a gas.", "url": PAGE2_URL},
                    {"claim": "The gas irritates your eyes, so they make tears to wash it away.", "url": PAGE2_URL},
                    {"claim": "Chilling an onion for 30 minutes before cutting slows the reaction.", "url": PAGE2_URL},
                    {"claim": "A sharp knife crushes fewer cells than a dull one.", "url": PAGE2_URL},
                    {"claim": "The gas is made within about 30 seconds of cutting.", "url": PAGE2_URL}]}

QUOTES = {  # claim -> exact supporting sentence in the page text
    STONES["answer"]: "Thin sheets of ice pushed by light wind move the rocks across Racetrack Playa.",
    STONES["facts"][0]["claim"]: "Racetrack Playa is a dry lakebed in Death Valley National Park, California.",
    STONES["facts"][1]["claim"]: "Some of the rocks on the playa weigh up to 700 pounds.",
    STONES["facts"][2]["claim"]: "In winter, rain can form a shallow pond only a few inches deep, which freezes into thin sheets of ice at night.",
    STONES["facts"][3]["claim"]: "Scientists first saw the rocks move in December 2013, when more than 60 rocks moved in a single event.",
    STONES["facts"][4]["claim"]: "Scientists first saw the rocks move in December 2013, when more than 60 rocks moved in a single event.",
    ONIONS["answer"]: "The gas reaches your eyes and irritates them, so your eyes make tears to wash it away.",
    ONIONS["facts"][0]["claim"]: "Cutting an onion breaks its cells and releases enzymes that make a gas called syn-propanethial-S-oxide.",
    ONIONS["facts"][1]["claim"]: "The gas reaches your eyes and irritates them, so your eyes make tears to wash it away.",
    ONIONS["facts"][2]["claim"]: "Chilling an onion for 30 minutes before cutting slows the reaction.",
    ONIONS["facts"][3]["claim"]: "A sharp knife crushes fewer cells than a dull one, so it releases less of the gas.",
    ONIONS["facts"][4]["claim"]: "The tear gas from onions is made within about 30 seconds of cutting.",
}


def facts_for(topic):
    claims = [(topic["answer"], True)] + [(f["claim"], False) for f in topic["facts"]]
    url = topic["facts"][0]["url"]
    return [{"claim": c, "quote": QUOTES[c], "url": url, "core": core} for c, core in claims]


def stones_draft():
    return {
        "title": "How do Death Valley's rocks move by themselves?", "theme": "desert",
        "answer_paragraph": "On Racetrack Playa in Death Valley National Park, California, rare winter rain makes a "
                            "shallow pond that freezes into thin ice; light wind pushes the ice, and the ice pushes the rocks.",
        "source_names": "National Park Service (Death Valley: Racetrack Playa)",
        "tags": ["death valley", "sailing stones", "science", "California"],
        "hook": {"emoji": "🪨", "question": "how do rocks move?", "hi": ["legs", "slide"],
                 "lines": ["Rocks don't have legs.", "So how do these rocks in Death Valley slide across the desert?"]},
        "locator": {"lines": ["It's a dry lakebed called Racetrack Playa, in California."], "hi": ["racetrack", "california"],
                    "map": {"views": [{"lat": 38.5, "lon": -104.0, "span": 42}, {"lat": 37.0, "lon": -119.6, "span": 11}],
                            "states": ["California"], "pin": {"lat": 36.68, "lon": -117.55},
                            "label": "Racetrack Playa", "sub": "DEATH VALLEY, CALIFORNIA",
                            "marks": [{"text": "PACIFIC", "lat": 34.6, "lon": -121.6}]}},
        "scenes": [
            {"painter": "g_stat", "emoji": "🪨", "value": 700.0, "suffix": " LB", "label": "HEAVIEST ROCKS",
             "lines": ["Some of these rocks weigh up to 700 pounds.", "And they leave long trails behind them."],
             "hi": ["700", "pounds", "zebra"]},
            {"painter": "g_chain", "steps": [{"emoji": "🌧️", "label": "RAIN"}, {"emoji": "🧊", "label": "THIN ICE"},
                                             {"emoji": "💨", "label": "LIGHT WIND"}],
             "lines": ["Here's the trick. Rare winter rain makes a pond just a few inches deep.",
                       "It freezes into thin ice, and a light breeze pushes it."], "hi": ["pond", "ice"]},
            {"painter": "g_gag", "emoji": "🦶", "stamp": "NO LEGS",
             "lines": ["So no, the rocks are not sneaking out at night.", "No legs. I asked."], "hi": ["sneaking"]},
            {"painter": "g_compare", "left": {"emoji": "🌪️", "label": "MONSTER WINDS"},
             "right": {"emoji": "🧊", "label": "THIN ICE"}, "verdict": "ICE WINS",
             "lines": ["In December 2013, scientists finally watched more than 60 rocks move at once.",
                       "Not monster winds. Thin ice and a light breeze."], "hi": ["2013", "60"]},
            {"painter": "g_payoff", "emoji": "🧊", "answer": "WIND-PUSHED ICE MOVES THE ROCKS",
             "lines": ["So the rocks ride on ice pushed by the wind.", "Just please don't move them yourself."],
             "hi": ["ice", "wind"]},
        ]}


def onions_draft():
    return {
        "title": "Why do onions make you cry?", "theme": "lab",
        "answer_paragraph": "Cutting an onion breaks its cells and releases enzymes that make a gas. The gas irritates "
                            "your eyes, so they make tears to wash it away.",
        "source_names": "U.S. Department of Agriculture (onions)",
        "tags": ["onions", "cooking", "science"],
        "hook": {"emoji": "🧅", "question": "WHY DO YOU CRY?", "hi": ["cry"],
                 "lines": ["You're not sad. It's just an onion.", "So why does cutting one make you cry?"]},
        "locator": None,
        "scenes": [
            {"painter": "g_chain", "steps": [{"emoji": "🔪", "label": "CUT"}, {"emoji": "💨", "label": "GAS"},
                                             {"emoji": "😢", "label": "TEARS"}],
             "lines": ["Cutting an onion breaks its cells and releases enzymes that make a gas.",
                       "That gas drifts up to your eyes, and tears wash it out."], "hi": ["gas", "enzymes"]},
            {"painter": "g_labels", "emoji": "👁️", "labels": ["IRRITATED", "TEARS ON"],
             "lines": ["It irritates your eyes, so they make tears to wash it away.",
                       "Your eyes are basically doing the dishes."], "hi": ["tears"]},
            {"painter": "g_gag", "emoji": "🥽", "stamp": "SAFETY FIRST",
             "lines": ["Yes, you could wear swim goggles in the kitchen.", "Safety first. Nobody will judge. Much."], "hi": ["goggles"]},
            {"painter": "g_stat", "emoji": "❄️", "value": 30, "suffix": " MIN", "label": "CHILL IT FIRST",
             "lines": ["Chilling the onion for 30 minutes slows the reaction down.",
                       "And a sharp knife crushes fewer cells than a dull one."], "hi": ["30", "sharp"]},
            {"painter": "g_payoff", "emoji": "🧅", "answer": "A GAS MAKES YOUR EYES WATER",
             "lines": ["So the tears are your eyes washing away a gas.", "Not feelings. Chemistry."],
             "hi": ["gas", "chemistry"]},
        ]}


REVIEW_OK = {"facts": {"score": 10, "wrong_or_unsupported": []},
             "interest_windows": [{"start_s": a, "end_s": min(a + 10, 52), "score": 9, "reason": "new beat"}
                                  for a in range(0, 52, 10)],
             "first_time_viewer": {"score": 9, "knows_where": True, "where_is_this": "Death Valley, California, USA",
                                   "confusions": []},
             "render_qc": {"score": 9, "issues": []}, "tone": {"score": 9, "notes": "fun"}, "logic": {"score": 9, "flaws": []},
             "voice": {"score": 9, "notes": "natural"}, "must_fix": []}


class FakeGem:
    """Stands in for daily.gemini.Gemini: answers by schema; any handler may raise."""
    model = "fake"

    def __init__(self, topics_list=None, drafts=None, review_answer=None, fail_on=None, verdict_override=None,
                 extract=None):
        self.extract = extract or {"answer": {"claim": "", "page": "", "quote": ""}, "facts": []}
        self.topics_list = topics_list or []
        self.drafts = drafts or {}
        self.review_answer = review_answer
        self.fail_on = fail_on or set()
        self.verdict_override = verdict_override or {}
        self.calls = 0
        self.prompts = []

    def generate_json(self, parts, schema, system=None, grounded=False, temperature=0.7, json_retries=1,
                      with_meta=False, drop_bad=None):
        self.calls += 1
        text = parts if isinstance(parts, str) else " ".join(p.get("text", "") for p in parts)
        self.prompts.append(text)
        if schema is topics.TOPIC_SCHEMA:
            if "topics" in self.fail_on:
                raise GeminiError("HTTP 500 after retries")
            obj = {"topics": copy.deepcopy(self.topics_list)}
            return (obj, []) if with_meta else obj
        if schema is factcheck.VERDICT_SCHEMA:
            if "factcheck" in self.fail_on:
                raise GeminiError("quota")
            out = []
            for ln in text.split("\n"):
                if ln.startswith("[C"):
                    cid, claim = ln[1:].split("] ", 1)
                    q = self.verdict_override.get(claim, QUOTES.get(claim, ""))
                    out.append({"id": cid, "supported": bool(q), "page": "P1" if q else "", "quote": q})
            return {"verdicts": out}
        if schema is factcheck.EXTRACT_SCHEMA:
            return copy.deepcopy(self.extract)
        if schema is write.DRAFT_SCHEMA:
            if "write" in self.fail_on:
                raise GeminiError("blocked")
            for q, d in self.drafts.items():
                if q in text:
                    return copy.deepcopy(d)
            raise GeminiError("no draft")
        if schema is review.REVIEW_SCHEMA:
            if "review" in self.fail_on:
                raise GeminiError("HTTP 503")
            return copy.deepcopy(self.review_answer)
        raise AssertionError("unexpected schema")

    def upload_file(self, path, mime="video/mp4"):
        return {"name": "files/x", "uri": "https://files/x", "mimeType": mime, "state": "ACTIVE"}

    def delete_file(self, name):
        pass


class FakeFetcher:
    def __init__(self, pages=None):
        self.pages = pages if pages is not None else {
            PAGE_URL: factcheck.Page(PAGE_URL, PAGE_URL, "Racetrack", PAGE_TEXT),
            PAGE2_URL: factcheck.Page(PAGE2_URL, PAGE2_URL, "Onions", PAGE2_TEXT)}

    def get(self, url):
        if url not in self.pages:
            raise factcheck.FetchError("HTTP 404")
        return self.pages[url]


def stones_script(next_topic=ONIONS):
    return write.assemble(stones_draft(), STONES, facts_for(STONES), "d20261201_01", next_topic)


# ------------------------------------------------------------------ Gemini client

class FakeResp:
    def __init__(self, status, body, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = json.dumps(body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    def request(self, method, url, headers=None, timeout=None, **kw):
        self.sent.append((method, url, headers, kw))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _answer(text):
    return FakeResp(200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]})


SIMPLE = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer", "minimum": 1}}}


def test_gemini_retries_429_then_succeeds_and_keeps_key_out_of_url():
    sleeps = []
    s = FakeSession([FakeResp(429, {"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                                           "retryDelay": "12s"}]}}),
                     FakeResp(503, {}), _answer('{"a": 3}')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=sleeps.append, clock=lambda: 0.0, min_interval=0)
    assert g.generate_json("hi", SIMPLE) == {"a": 3}
    assert any(x >= 12 for x in sleeps)
    assert all("KEY" not in url for _, url, _, _ in s.sent)
    assert s.sent[-1][2]["x-goog-api-key"] == "KEY"
    body = s.sent[-1][3]["json"]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["responseSchema"]["type"] == "OBJECT"


def test_gemini_gives_up_and_raises():
    s = FakeSession([FakeResp(500, {})] * 3)
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, max_retries=2, min_interval=0)
    with pytest.raises(GeminiError):
        g.generate_json("hi", SIMPLE)
    s = FakeSession([FakeResp(400, {"error": "bad"})])
    with pytest.raises(GeminiError):
        Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, min_interval=0).generate("hi")


def test_gemini_offschema_json_raises_after_one_reask():
    s = FakeSession([_answer('{"a": 0}'), _answer('not json at all')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0)
    with pytest.raises(GeminiError):
        g.generate_json("hi", SIMPLE)


def test_gemini_grounded_parses_fenced_json_and_no_key_means_error(monkeypatch):
    s = FakeSession([_answer('Here you go:\n```json\n{"a": 5}\n```')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0)
    assert g.generate_json("q", SIMPLE, grounded=True) == {"a": 5}
    assert s.sent[0][3]["json"]["tools"] == [{"google_search": {}}]
    assert "responseMimeType" not in s.sent[0][3]["json"]["generationConfig"]
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(GeminiError):
        Gemini()


def test_gemini_rate_limit_spaces_calls():
    t = [0.0]
    sleeps = []

    def sleep(x):
        sleeps.append(x)
        t[0] += x
    s = FakeSession([_answer('{"a": 1}'), _answer('{"a": 1}')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=sleep, clock=lambda: t[0], min_interval=6.5)
    g.generate_json("a", SIMPLE)
    g.generate_json("b", SIMPLE)
    assert sleeps and abs(sleeps[0] - 6.5) < 1e-6


def test_validate_and_extract():
    assert validate({"a": 2}, SIMPLE) == []
    assert validate({"a": True}, SIMPLE)
    assert validate({}, SIMPLE)
    assert extract_json('noise {"x": "}"} tail') == {"x": "}"}


# ------------------------------------------------------------------ common helpers

def test_numbers_in():
    assert common.numbers_in("weigh up to seven hundred pounds") == {700.0}
    assert common.numbers_in("since the 1940s, 1,200 feet and 2.5 miles") == {1940.0, 1200.0, 2.5}
    assert common.numbers_in("this one in Death Valley") == set()
    assert common.numbers_in("one hundred and twenty-five volcanoes") == {125.0}
    assert common.numbers_in("two years before") == {2.0}


def test_sources_and_duplicates():
    assert common.source_allowed("https://www.nps.gov/x")
    assert common.source_allowed("https://sandiegozoo.org/animals/flamingo")
    assert not common.source_allowed("https://en.wikipedia.org/wiki/Flamingo")
    assert not common.source_allowed("https://www.youtube.com/watch?v=1")
    assert not common.source_allowed("https://someblog.example.com/post")
    assert not common.source_allowed("http://www.nps.gov/x")
    done = common.load_done(Path("/nonexistent"))
    assert len(done) == 11
    assert any(common.is_near_duplicate({"subject": "flamingo legs", "question": "Why do flamingos stand on one leg?"}, d)
               for d in done)
    assert not any(common.is_near_duplicate({"subject": "onion tears", "question": "Why do onions make you cry?"}, d)
                   for d in done)


def test_topics_done_seeded():
    data = json.loads((ROOT / "channel" / "topics_done.json").read_text())["topics"]
    assert len(data) >= 11 and {d["category"] for d in data} <= set(common.CATEGORIES)


# ------------------------------------------------------------------ topics

def test_propose_filters_duplicates_and_bad_sources():
    dup = dict(copy.deepcopy(STONES), subject="Death Valley sailing stones", question="How do Death Valley's rocks move?")
    wiki = copy.deepcopy(ONIONS)
    for f in wiki["facts"]:
        f["url"] = "https://en.wikipedia.org/wiki/Onion"
    good = copy.deepcopy(ONIONS)
    gem = FakeGem(topics_list=[dup, wiki, good, copy.deepcopy(good)])
    res = topics.propose(gem, common.load_done(Path("/nonexistent")), dt.date(2026, 12, 1))
    assert [t["subject"] for t in res["candidates"]] == ["onion tears"]
    reasons = " ".join(r["reason"] for r in res["rejected"])
    assert "repeat" in reasons and "authoritative" in reasons


def test_order_never_repeats_category_back_to_back():
    ts = [{"category": c, "subject": str(i)} for i, c in enumerate(["food", "food", "nature", "food", "space"])]
    out = topics.order(ts, last_category="food")
    cats = [t["category"] for t in out]
    assert cats[0] != "food" and all(a != b for a, b in zip(cats, cats[1:]))


# ------------------------------------------------------------------ factcheck

def test_html_to_text():
    html = ("<html><head><title>T</title><style>p{}</style></head><body><nav>Menu</nav><p>First &amp; fine.</p>"
            "<script>x=1</script><div>Second  line</div><footer>foot</footer></body></html>")
    text, title = factcheck.html_to_text(html)
    assert title == "T" and text == "First & fine.\nSecond line"


def test_factcheck_keeps_supported_facts():
    res = factcheck.check_topic(FakeGem(), copy.deepcopy(STONES), FakeFetcher())
    assert res["ok"] and len(res["facts"]) == 6 and res["facts"][0]["core"]


def test_quote_not_found_in_page_drops_the_fact():
    bad = STONES["facts"][1]["claim"]
    gem = FakeGem(verdict_override={bad: "Some of the rocks on the playa weigh up to 900 pounds, scientists say."})
    res = factcheck.check_topic(gem, copy.deepcopy(STONES), FakeFetcher())
    assert bad not in [f["claim"] for f in res["facts"]]
    assert any(d["claim"] == bad and "quote not found" in d["reason"] for d in res["dropped"])
    assert res["ok"]                                   # 4 facts + core still stand


def test_number_in_claim_missing_from_quote_drops_the_fact():
    t = copy.deepcopy(STONES)
    t["facts"][1]["claim"] = "Some rocks weigh up to 750 pounds."
    gem = FakeGem(verdict_override={t["facts"][1]["claim"]: QUOTES[STONES["facts"][1]["claim"]]})
    res = factcheck.check_topic(gem, t, FakeFetcher())
    assert any("number" in d["reason"] for d in res["dropped"])


def test_topic_dropped_when_core_unsupported_or_too_few_facts():
    gem = FakeGem(verdict_override={STONES["answer"]: ""})
    res = factcheck.check_topic(gem, copy.deepcopy(STONES), FakeFetcher())
    assert not res["ok"] and "core" in res["reason"]
    gem = FakeGem(verdict_override={STONES["facts"][i]["claim"]: "" for i in range(2)})
    res = factcheck.check_topic(gem, copy.deepcopy(STONES), FakeFetcher())
    assert not res["ok"] and "only 3" in res["reason"]
    res = factcheck.check_topic(FakeGem(), copy.deepcopy(STONES), FakeFetcher(pages={}))
    assert not res["ok"] and "fetched" in res["reason"]


def test_factcheck_gemini_error_propagates():
    with pytest.raises(GeminiError):
        factcheck.check_topic(FakeGem(fail_on={"factcheck"}), copy.deepcopy(STONES), FakeFetcher())


# ------------------------------------------------------------------ write + lint

def test_assembled_script_passes_lint_and_has_fixed_parts():
    s = stones_script()
    assert lint.lint(s, facts_for(STONES), facts_for(ONIONS)) == []
    assert s["scenes"][1] == common.OPENER
    assert s["scenes"][2]["painter"] == "locator" and s["scenes"][2]["map"]["label"] == "RACETRACK PLAYA"
    assert s["scenes"][0]["question"] == "HOW DO ROCKS MOVE?"
    assert s["scenes"][-1]["next"] == "ONIONS:\nWHY TEARS?"
    assert "zebra" not in s["scenes"][3]["hi"] and s["scenes"][3]["value"] == 700
    assert s["description"].endswith("\n\nAnimated with code. Narration is an AI voice. Emoji graphics: Twemoji, CC BY 4.0.")
    assert s["description"].split("\n\n")[1].startswith("Sources: National Park Service")
    assert s["sources"] == [PAGE_URL] and s["module"] == "generic"
    assert 30 <= common.estimate_seconds(s) <= 58


def test_lint_number_check():
    s = stones_script()
    s["scenes"][3]["lines"][0] = "Some of these rocks weigh up to eight hundred pounds."
    probs = lint.lint(s, facts_for(STONES), facts_for(ONIONS))
    assert any("800" in p for p in probs)
    s = stones_script()
    s["scenes"][3]["value"] = 750
    assert any("750" in p for p in lint.lint(s, facts_for(STONES), facts_for(ONIONS)))
    s = stones_script()
    s["title"] = "How did 40 rocks move in Death Valley?"
    assert any("title" in p and "40" in p for p in lint.lint(s, facts_for(STONES), facts_for(ONIONS)))


def test_lint_structure_rule21_and_length():
    f, nf = facts_for(STONES), facts_for(ONIONS)
    s = stones_script()
    s["scenes"][1], s["scenes"][2] = s["scenes"][2], s["scenes"][1]
    assert any("opener" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    s["scenes"][2]["map"]["pin"] = [40.0, -100.0]           # Kansas, not California
    assert any("pin" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    s["title"] = "How do these rocks move by themselves?"
    assert any("rule 21" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    del s["scenes"][2]
    assert any("locator" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    s["scenes"][4]["lines"] = s["scenes"][4]["lines"] * 4
    assert any("narration" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    s["description"] = s["description"].replace("Emoji graphics: Twemoji, CC BY 4.0.", "")
    assert any("description" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    s["scenes"][0]["lines"] = ["Rocks don't have legs. How do they slide?"]
    assert any("hook" in p for p in lint.lint(s, f, nf))
    s = stones_script()
    s["scenes"][5]["emoji"] = "XX"
    assert any("emoji" in p for p in lint.lint(s, f, nf))


def test_write_repair_round_fixes_problems():
    bad = stones_draft()
    bad["scenes"][0]["lines"][0] = "Some of these rocks weigh up to 900 pounds."
    calls = []

    class Gem(FakeGem):
        def generate_json(self, parts, schema, **kw):
            calls.append(parts)
            return copy.deepcopy(bad if len(calls) == 1 else stones_draft())
    s, probs, _ = write.write(Gem(), STONES, facts_for(STONES), "d20261201_01", ONIONS, lint.lint, facts_for(ONIONS))
    assert probs == [] and len(calls) == 2 and "900 is not in any supported fact" in calls[1]


# ------------------------------------------------------------------ plan (end to end with fakes)

def test_plan_end_to_end(tmp_path):
    gem = FakeGem(topics_list=[copy.deepcopy(STONES), copy.deepcopy(ONIONS)],
                  drafts={STONES["question"]: stones_draft(), ONIONS["question"]: onions_draft()})
    done = [{"subject": "flamingos color", "question": "Why are flamingos pink?", "category": "animals"}]
    rec = run_daily.plan(dt.date(2026, 12, 1), "2026-12-01", 10, gem, FakeFetcher(), tmp_path, done=done, log=lambda *a: None, editor=PassEditor())
    assert [m["id"] for m in rec["made"]] == ["d20261201_01", "d20261201_02"]
    s1 = json.loads((tmp_path / "d20261201_01.json").read_text())
    s2 = json.loads((tmp_path / "d20261201_02.json").read_text())
    assert "Next up" in s1["scenes"][-1]["lines"][0]                 # first teases the second
    assert s2["scenes"][-1]["next"] == "A NEW WHY:\nEVERY DAY"       # last has the generic end card
    assert (tmp_path / "d20261201_01.facts.json").exists() and (tmp_path / "plan.json").exists()


def test_plan_lint_problem_drops_topic(tmp_path):
    bad = onions_draft()
    bad["scenes"][3]["lines"][0] = "Chilling the onion for 45 minutes slows the reaction down."
    gem = FakeGem(topics_list=[copy.deepcopy(STONES), copy.deepcopy(ONIONS)],
                  drafts={STONES["question"]: stones_draft(), ONIONS["question"]: bad})
    rec = run_daily.plan(dt.date(2026, 12, 1), "2026-12-01", 10, gem, FakeFetcher(), tmp_path, done=[], log=lambda *a: None, editor=PassEditor())
    assert [m["title"] for m in rec["made"]] == [stones_draft()["title"]]
    assert any(c["stage"] == "write+lint" and c["outcome"] == "dropped" and "45" in c["reason"] for c in rec["candidates"])


def test_plan_gemini_error_means_no_scripts(tmp_path, monkeypatch):
    gem = FakeGem(fail_on={"topics"})
    with pytest.raises(GeminiError):
        run_daily.plan(dt.date(2026, 12, 1), "2026-12-01", 10, gem, FakeFetcher(), tmp_path, done=[], log=lambda *a: None, editor=PassEditor())
    gem = FakeGem(topics_list=[copy.deepcopy(STONES)], fail_on={"write"}, drafts={})
    rec = run_daily.plan(dt.date(2026, 12, 1), "2026-12-01", 10, gem, FakeFetcher(), tmp_path / "b", done=[], log=lambda *a: None, editor=PassEditor())
    assert rec["made"] == []


def test_plan_cli_failure_and_backlog(tmp_path, monkeypatch):
    out, ups, gho = tmp_path / "pub", tmp_path / "uploads", tmp_path / "gho"
    ups.mkdir()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    rc = run_daily.main(["plan", "--date", "2026-12-01", "--out", str(out), "--uploads-dir", str(ups),
                         "--scripts-root", str(tmp_path / "s"), "--github-output", str(gho)])
    assert rc == 0 and "status=failed" in gho.read_text() and "count=0" in gho.read_text()
    plan = json.loads((tmp_path / "s" / "2026-12-01" / "plan.json").read_text())
    assert plan["status"] == "failed" and "GEMINI_API_KEY" in plan["error"]
    # a backlog of 10 (the daily goal) means no new Shorts (and no Gemini call)
    for i in range(10):
        (ups / f"s9{i:02d}_gus.json").write_text(json.dumps({"id": f"s9{i:02d}", "channel": "Gus Asks Why"}))
    gho.write_text("")
    run_daily.main(["plan", "--date", "2026-12-02", "--out", str(out), "--uploads-dir", str(ups),
                    "--scripts-root", str(tmp_path / "s"), "--github-output", str(gho)])
    assert "status=backlog" in gho.read_text() and "backlog=10" in gho.read_text()


# ------------------------------------------------------------------ review

def test_evaluate_passes_good_review():
    ev = review.evaluate(REVIEW_OK, stones_script(), 52.0)
    assert ev["passed"], ev["problems"]


@pytest.mark.parametrize("mutate, expect", [
    (lambda r: r["tone"].pop("score"), "tone"),
    (lambda r: r["logic"].update(score=6), "logic"),
    (lambda r: r["logic"]["flaws"].append("three shades but no reason given"), "logic flaw"),
    (lambda r: r.pop("voice"), "voice"),
    (lambda r: r.pop("render_qc"), "render_qc"),
    (lambda r: r["facts"].__setitem__("score", "10"), "facts"),
    (lambda r: r["interest_windows"][2].__setitem__("score", 7), "interest below 8"),
    (lambda r: r.__setitem__("interest_windows", r["interest_windows"][:2]), "cover"),
    (lambda r: r["first_time_viewer"].__setitem__("score", 8), "first_time_viewer"),
    (lambda r: r["first_time_viewer"].__setitem__("where_is_this", "somewhere in a desert"), "where"),
    (lambda r: r["first_time_viewer"].__setitem__("knows_where", False), "where"),
    (lambda r: r["facts"]["wrong_or_unsupported"].append("700 pounds"), "wrong"),
    (lambda r: r["must_fix"].append("label under the like button"), "must fix"),
    (lambda r: r["render_qc"].__setitem__("score", 11), "render_qc"),
])
def test_evaluate_missing_or_low_score_fails(mutate, expect):
    r = copy.deepcopy(REVIEW_OK)
    mutate(r)
    ev = review.evaluate(r, stones_script(), 52.0)
    assert not ev["passed"] and any(expect in p for p in ev["problems"]), ev["problems"]
    assert not review.evaluate(None, stones_script(), 52.0)["passed"]


def _fake_run(dur=52.0, lufs=-15.0, peak=-1.4, silence="", black="", freeze=""):
    def run(cmd):
        if cmd[0] == "ffprobe":
            return SimpleNamespace(returncode=0, stdout=json.dumps({"format": {"duration": str(dur)}, "streams": [
                {"codec_type": "video", "width": 1080, "height": 1920},
                {"codec_type": "audio", "duration": str(dur)}]}), stderr="")
        if "-vn" in cmd:
            return SimpleNamespace(returncode=0, stdout="", stderr=silence + f"""
Summary:
  Integrated loudness:
    I:         {lufs} LUFS
  True peak:
    Peak:      {peak} dBFS""")
        return SimpleNamespace(returncode=0, stdout="", stderr=black + freeze)
    return run


def test_code_qc(tmp_path):
    mp4 = tmp_path / "a.mp4"
    mp4.write_bytes(b"x")
    assert review.code_qc(mp4, run=_fake_run())["passed"]
    assert not review.code_qc(mp4, run=_fake_run(dur=61.0))["passed"]
    assert not review.code_qc(mp4, run=_fake_run(lufs=-24.0))["passed"]
    assert not review.code_qc(mp4, run=_fake_run(silence="[silencedetect] silence_start: 20.5\n"))["passed"]
    assert review.code_qc(mp4, run=_fake_run(silence="[silencedetect] silence_start: 51.2\n"))["passed"]
    assert not review.code_qc(mp4, run=_fake_run(black="black_start:3 black_end:4"))["passed"]
    assert not review.code_qc(mp4, run=_fake_run(freeze="freeze_start: 10"))["passed"]
    assert not review.code_qc(tmp_path / "missing.mp4", run=_fake_run())["passed"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_code_qc_real_ffmpeg(tmp_path):
    mp4 = tmp_path / "t.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "21",
                    "-af", "volume=0.25", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest",
                    str(mp4)], check=True)
    r = review.code_qc(mp4)
    assert r["duration_s"] > 20 and r["black_segments"] == 0 and r["frozen_segments"] == 0
    assert r["lufs"] is not None and r["true_peak_db"] is not None


def test_review_gemini_error_is_a_recorded_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "picture_check", lambda d, s: {"passed": True, "problems": []})
    s = stones_script()
    (tmp_path / f"{s['id']}.mp4").write_bytes(b"x")
    (tmp_path / "sync.json").write_text(json.dumps({"passed": True, "problems": []}))
    res = review.review(tmp_path, s, facts_for(STONES), FakeGem(fail_on={"review"}), run=_fake_run())
    assert res["passed"] is False and "review error" in res["problems"][0]
    assert json.loads((tmp_path / "review.json").read_text())["passed"] is False
    res = review.review(tmp_path, s, facts_for(STONES), FakeGem(review_answer=REVIEW_OK), run=_fake_run())
    assert res["passed"] is True


# ------------------------------------------------------------------ gate / upload / schedule / report

DAY = "2026-12-01"


def make_day(out: Path, n: int, failing=(), day=DAY):
    """A day folder on 'shorts-output' with n rendered, reviewed Shorts; ids in `failing` fail review."""
    dd = out / "daily" / day
    made = []
    for i in range(1, n + 1):
        s = stones_script()
        s["id"] = run_daily.sid_for(day, i)
        s["title"] = f"How do Death Valley's rocks move? Part {chr(64 + i)}"
        d = dd / s["id"]
        d.mkdir(parents=True)
        (d / f"{s['id']}.mp4").write_bytes(b"mp4")
        (d / "script.json").write_text(json.dumps(s))
        (d / "facts.json").write_text(json.dumps(facts_for(STONES)))
        meta = {k: s[k] for k in ("id", "title", "description", "tags", "sources")}      # as make_short writes it
        meta.update(made_for_kids=False, privacy="private", altered_or_synthetic=True, place=s["place"])
        (d / "metadata.json").write_text(json.dumps(meta))
        (d / "render_ok.json").write_text(json.dumps({"ok": True}))
        rv = copy.deepcopy(REVIEW_OK)
        if s["id"] in failing:
            rv["tone"]["score"] = 6
        ev = review.evaluate(rv, s, 52.0)
        (d / "review.json").write_text(json.dumps({"id": s["id"], "passed": ev["passed"], "problems": ev["problems"],
                                                   "code_qc": {"passed": True, "duration_s": 52.0}, "gemini": rv,
                                                   "evaluation": ev}))
        made.append({"id": s["id"], "title": s["title"], "subject": f"rocks {i}", "question": f"q{i}",
                     "category": "nature", "place": s["place"], "lint": "passed", "lint_problems": []})
    (dd / "plan.json").write_text(json.dumps({"date": day[:10], "day": day, "status": "planned", "made": made,
                                              "candidates": []}))
    return [m["id"] for m in made]


class LimitError(Exception):
    """Shaped like googleapiclient.errors.HttpError."""

    def __init__(self, reason="uploadLimitExceeded", status=400):
        self.resp = SimpleNamespace(status=status)
        self.content = json.dumps({"error": {"code": status, "errors": [{"reason": reason}],
                                             "message": "The user has exceeded the number of videos they may upload."}}).encode()
        super().__init__(f"<HttpError {status}>")


class FakeUploader:
    def __init__(self, fail_at=None, exc=None):
        self.done, self.fail_at, self.exc = [], fail_at, exc

    def __call__(self, request, stem, render_dir, record_dir):
        if self.fail_at is not None and len(self.done) == self.fail_at:
            raise self.exc or LimitError()
        assert (Path(render_dir) / request["id"] / f"{request['id']}.mp4").exists()
        vid = f"VID{request['id']}"
        rec = {"id": request["id"], "video_id": vid, "privacy": "private", "title": request["id"]}
        (Path(record_dir) / "uploads").mkdir(parents=True, exist_ok=True)
        (Path(record_dir) / "uploads" / f"{stem}.json").write_text(json.dumps(rec))
        self.done.append(request["id"])
        return rec


def test_gate_blocks_failed_and_missing(tmp_path):
    ids = make_day(tmp_path, 3, failing={"d20261201_02"})
    dd = tmp_path / "daily" / DAY
    assert run_daily.gate(dd, ids[0]) == []
    assert any("review" in w for w in run_daily.gate(dd, ids[1]))
    (dd / ids[2] / "review.json").unlink()
    assert run_daily.gate(dd, ids[2]) == ["no review"]
    (dd / ids[0] / "render_ok.json").unlink()
    assert "render failed or missing" in run_daily.gate(dd, ids[0])
    # a tampered review that says passed but whose scores don't pass is caught by the re-check
    rv = json.loads((dd / ids[1] / "review.json").read_text())
    rv["passed"] = True
    (dd / ids[1] / "review.json").write_text(json.dumps(rv))
    assert any("re-check" in w for w in run_daily.gate(dd, ids[1]))


def test_failed_shorts_are_never_uploaded(tmp_path):
    ids = make_day(tmp_path, 3, failing={"d20261201_02"})
    up = FakeUploader()
    st = run_daily.upload(DAY, tmp_path, tmp_path / "none", uploader=up)
    assert up.done == [ids[0], ids[2]]
    assert [x["id"] for x in st["not_uploaded"]] == [ids[1]]


def test_upload_limit_stops_and_queues_rest(tmp_path):
    ids = make_day(tmp_path, 5)
    up = FakeUploader(fail_at=2)
    st = run_daily.upload(DAY, tmp_path, tmp_path / "none", uploader=up)
    assert up.done == ids[:2]
    assert st["stopped"] == "YouTube daily upload limit" and st["limit_reason"] == "uploadLimitExceeded"
    pend = json.loads((tmp_path / "daily" / "pending.json").read_text())["items"]
    assert [p["id"] for p in pend] == ids[2:]
    rep = run_daily.report(DAY, tmp_path)
    assert [r["status"] for r in rep["shorts"]] == ["private", "private", "queued", "queued", "queued"]
    md = (tmp_path / "daily" / DAY / "report.md").read_text()
    assert md.count("queued: YouTube daily upload limit") == 3


def test_quota_exceeded_403_also_stops(tmp_path):
    make_day(tmp_path, 2)
    up = FakeUploader(fail_at=0, exc=LimitError("quotaExceeded", 403))
    st = run_daily.upload(DAY, tmp_path, tmp_path / "none", uploader=up)
    assert up.done == [] and st["stopped"] and len(st["queued"]) == 2
    assert run_daily.upload_limit_reason(LimitError("quotaExceeded", 403)) == "quotaExceeded"
    assert run_daily.upload_limit_reason(LimitError("forbidden", 403)) is None
    assert run_daily.upload_limit_reason(ValueError("boom")) is None


def test_next_run_uploads_backlog_first_and_caps_at_10(tmp_path):
    uploads_dir = tmp_path / "requests"
    uploads_dir.mkdir()
    for sid in ("s007", "s010"):                                   # old requests with no upload record
        (uploads_dir / f"{sid}_gus.json").write_text(json.dumps({"id": sid, "channel": "Gus Asks Why"}))
        (tmp_path / sid).mkdir()
        (tmp_path / sid / f"{sid}.mp4").write_bytes(b"x")
    (uploads_dir / "s003_gus.json").write_text(json.dumps({"id": "s003", "channel": "Gus Asks Why"}))
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads" / "s003_gus.json").write_text("{}")      # already uploaded: not backlog
    old = make_day(tmp_path, 4, day="2026-11-30")
    run_daily.upload("2026-11-30", tmp_path, uploads_dir, uploader=FakeUploader(fail_at=2))   # s007, s010, then limit
    assert run_daily.backlog_size(uploads_dir, tmp_path) == 4      # 4 daily Shorts pending
    new = make_day(tmp_path, 8)
    up = FakeUploader()
    st = run_daily.upload(DAY, tmp_path, uploads_dir, uploader=up, cap=10)
    assert up.done[:4] == old and up.done[4:] == new[:6] and len(up.done) == 10
    assert [q["id"] for q in st["queued"]] == new[6:]
    assert all("cap" in q["reason"] for q in st["queued"])


def test_upload_with_mocked_youtube_client(tmp_path, monkeypatch):
    """The real upload path (shorts/upload_short.py) with the YouTube client mocked: insert hits the limit."""
    pytest.importorskip("googleapiclient")
    import upload_short
    from googleapiclient.errors import HttpError

    ids = make_day(tmp_path, 3)
    inserted = []

    class Req:
        def __init__(self, n):
            self.n = n

        def next_chunk(self):
            if self.n >= 1:
                raise HttpError(SimpleNamespace(status=400, reason="Bad Request"),
                                json.dumps({"error": {"errors": [{"reason": "uploadLimitExceeded"}]}}).encode())
            inserted.append(self.n)
            return None, {"id": f"YT{self.n}"}

    class Videos:
        def insert(self, part, body, media_body):
            assert body["status"]["privacyStatus"] == "private"
            assert body["status"]["selfDeclaredMadeForKids"] is False
            assert body["status"]["containsSyntheticMedia"] is True
            return Req(len(inserted))

        def list(self, part, id):
            return SimpleNamespace(execute=lambda: {"items": [{"status": {"privacyStatus": "private",
                                                                          "uploadStatus": "uploaded"},
                                                               "snippet": {"title": "t"}}]})

    class YT:
        def channels(self):
            return SimpleNamespace(list=lambda **k: SimpleNamespace(
                execute=lambda: {"items": [{"id": "UC1", "snippet": {"title": "Gus Asks Why"}}]}))

        def videos(self):
            return Videos()

    monkeypatch.setattr(upload_short, "channel_creds", lambda ch: SimpleNamespace(valid=True))
    monkeypatch.setattr(upload_short, "build", lambda *a, **k: YT())
    monkeypatch.setattr(upload_short, "MediaFileUpload", lambda *a, **k: None)
    st = run_daily.upload(DAY, tmp_path, tmp_path / "none")
    assert not st["errors"], st["errors"]
    assert [u["video_id"] for u in st["uploaded"]] == ["YT0"]
    assert st["stopped"] == "YouTube daily upload limit"
    assert [p["id"] for p in json.loads((tmp_path / "daily" / "pending.json").read_text())["items"]] == ids[1:]


def test_publish_times_spread_through_the_day():
    day = dt.date(2026, 12, 1)
    ts = sp.publish_times(day, 10, dt.datetime(2026, 12, 1, 11, 0, tzinfo=UTC))
    et = [t.astimezone(sp.ET) for t in ts]
    assert et[0].strftime("%H:%M") == "10:00" and et[-1].strftime("%H:%M") == "19:30"
    assert ts[0] == dt.datetime(2026, 12, 1, 15, 0, tzinfo=UTC)          # 10 AM EST
    gaps = [(b - a).total_seconds() / 60 for a, b in zip(ts, ts[1:])]
    assert all(62 <= g <= 65 for g in gaps)
    late = sp.publish_times(day, 3, dt.datetime(2026, 12, 1, 20, 0, tzinfo=UTC))   # 3 PM ET run
    assert late[0] >= dt.datetime(2026, 12, 1, 20, 20, tzinfo=UTC)
    assert all((b - a) >= dt.timedelta(minutes=30) for a, b in zip(late, late[1:]))
    assert sp.publish_times(dt.date(2026, 7, 1), 1, dt.datetime(2026, 7, 1, 9, tzinfo=UTC))[0].hour == 14  # EDT
    with pytest.raises(ValueError):
        sp.publish_times(day, 2, dt.datetime(2026, 12, 1, 11, 0))


class FakeYT:
    def __init__(self, privacy="private", title="T", channel="UC1", stick=True):
        self.v = {"snippet": {"title": title, "channelId": channel},
                  "status": {"privacyStatus": privacy, "license": "youtube", "embeddable": True,
                             "selfDeclaredMadeForKids": False}}
        self.stick, self.updates = stick, []

    def videos(self):
        yt = self

        class V:
            def list(self, part, id):
                return SimpleNamespace(execute=lambda: {"items": [copy.deepcopy(yt.v)]})

            def update(self, part, body):
                def ex():
                    yt.updates.append(body)
                    if yt.stick:
                        yt.v["status"] = dict(body["status"])
                    return body
                return SimpleNamespace(execute=ex)
        return V()


def test_schedule_publish_sets_publish_at_and_refuses_unsafe():
    when = dt.datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    yt = FakeYT()
    res = sp.schedule(yt, {"UC1"}, "v1", when, "T")
    st = yt.updates[0]["status"]
    assert st["privacyStatus"] == "private" and st["publishAt"] == "2026-12-01T15:00:00Z"
    assert st["selfDeclaredMadeForKids"] is False and st["containsSyntheticMedia"] is True
    assert res["publish_at"] == "2026-12-01T15:00:00Z"
    for yt, err in ((FakeYT(privacy="public"), "not private"), (FakeYT(title="X"), "title"),
                    (FakeYT(channel="UC2"), "channel"), (FakeYT(stick=False), "did not stick")):
        with pytest.raises(sp.ScheduleError, match=err):
            sp.schedule(yt, {"UC1"}, "v1", when, "T")


def _uploaded_day(tmp_path, n=3, failing=()):
    ids = make_day(tmp_path, n, failing=failing)
    st = run_daily.upload(DAY, tmp_path, tmp_path / "none", uploader=FakeUploader())
    return ids, st


def test_schedule_only_gated_shorts_and_report(tmp_path):
    ids, _ = _uploaded_day(tmp_path, 3)
    dd = tmp_path / "daily" / DAY
    # after upload, one Short's review goes missing: it must not be scheduled
    (dd / ids[1] / "review.json").unlink()
    calls = []

    def connect(ch):
        yt = FakeYT()
        orig = yt.videos

        def videos():
            v = orig()
            lst = v.list

            def list_(part, id):
                yt.v["snippet"]["title"] = {f"VID{i}": t for i, t in zip(ids, titles)}[id]
                calls.append(id)
                return lst(part, id)
            v.list = list_
            return v
        yt.videos = videos
        return yt, {"UC1"}
    titles = [json.loads((dd / i / "script.json").read_text())["title"] for i in ids]
    st = run_daily.schedule(DAY, tmp_path, True, connect=connect, now=dt.datetime(2026, 12, 1, 11, tzinfo=UTC))
    assert [s["id"] for s in st["scheduled"]] == [ids[0], ids[2]]
    assert [k["id"] for k in st["kept_private"]] == [ids[1]]
    run_daily.report(DAY, tmp_path, done_path=tmp_path / "done.json")
    md = (dd / "report.md").read_text()
    lines = [ln for ln in md.splitlines() if ln[:2] in ("1.", "2.", "3.")]
    assert len(lines) == 3
    assert "https://youtube.com/shorts/VID" + ids[0] in lines[0] and "public at 10:00 AM ET, Dec 1" in lines[0]
    assert "kept private: no review" in lines[1]
    assert "facts 10 · interest 9/9/9/9/9/9 · viewer 9 · render 9 · tone 9" in lines[0]
    done = json.loads((tmp_path / "done.json").read_text())["topics"]
    assert [d["id"] for d in done[-3:]] == ids and done[-1]["status"] == "public"
    run_daily.report(DAY, tmp_path, done_path=tmp_path / "done.json")          # idempotent
    assert len(json.loads((tmp_path / "done.json").read_text())["topics"]) == len(done)


def test_auto_public_off_or_signin_failure_keeps_everything_private(tmp_path):
    _uploaded_day(tmp_path, 2)
    st = run_daily.schedule(DAY, tmp_path, False, connect=lambda ch: (FakeYT(), {"UC1"}))
    assert st["scheduled"] == [] and len(st["kept_private"]) == 2

    def boom(ch):
        raise RuntimeError("token expired")
    st = run_daily.schedule(DAY, tmp_path, True, connect=boom, now=dt.datetime(2026, 12, 1, 11, tzinfo=UTC))
    assert st["scheduled"] == [] and all("sign-in" in k["reason"] for k in st["kept_private"])


def test_report_marks_failed_not_uploaded(tmp_path):
    make_day(tmp_path, 2, failing={"d20261201_02"})
    run_daily.upload(DAY, tmp_path, tmp_path / "none", uploader=FakeUploader())
    rep = run_daily.report(DAY, tmp_path)
    assert rep["shorts"][1]["status"] == "failed"
    md = (tmp_path / "daily" / DAY / "report.md").read_text()
    assert "failed, not uploaded: review: tone 6 < 8" in md
    assert rep["shorts"][0]["status"] == "private"     # uploaded; schedule step not run yet -> stays private


def test_report_when_plan_failed(tmp_path):
    (tmp_path / "daily" / DAY).mkdir(parents=True)
    (tmp_path / "daily" / DAY / "plan.json").write_text(json.dumps({"date": DAY, "day": DAY, "status": "failed",
                                                                    "made": [], "error": "GeminiError: quota"}))
    rep = run_daily.report(DAY, tmp_path)
    assert rep["error"] == "GeminiError: quota"
    assert "Run failed before any Short was made" in (tmp_path / "daily" / DAY / "report.md").read_text()


def test_pick_model_newest_stable_flash():
    from daily.gemini import Gemini

    class R:
        status_code = 200
        text = ""

        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d

    class S:
        def request(self, method, url, **kw):
            return R({"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]}
                                 for n in ("gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.8-flash-lite",
                                           "gemini-4.0-flash-preview", "gemini-3.8-pro", "gemini-3.1-flash-002")]})

    g = Gemini(api_key="k", model="auto", session=S(), sleep=lambda s: None)
    assert g.model == "gemini-3.8-flash"


def test_quota_exhausted_falls_back_to_next_model_then_ungrounded():
    from daily.gemini import Gemini
    seen = []

    class R:
        def __init__(self, code, d):
            self.status_code, self.d, self.text = code, d, json.dumps(d)

        def json(self):
            return self.d

    class S:
        def request(self, method, url, **kw):
            if method == "GET":
                return R(200, {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]}
                                          for n in ("gemini-3.8-flash", "gemini-3.8-flash-lite")]})
            grounded = "tools" in kw["json"]
            seen.append((url.split("/models/")[1].split(":")[0], grounded))
            if grounded or "lite" not in url:
                return R(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota"}})
            return R(200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"a": 1}'}]}}]})

    g = Gemini(api_key="k", model="auto", session=S(), sleep=lambda s: None, min_interval=0)
    out = g.generate("hi", grounded=True)
    assert out["text"] == '{"a": 1}' and out["grounding"] == []
    assert seen[-1] == ("gemini-3.8-flash-lite", False)
    assert ("gemini-3.8-flash", True) in seen and ("gemini-3.8-flash", False) in seen


def test_daily_target_is_cap_or_youtubes_lower_limit(tmp_path):
    from daily import run_daily as rd
    out = tmp_path
    assert rd.CAP <= 3, "quality over volume: mass output risks YouTube's repetitive-content demonetization"
    assert rd.cap_target(out) == rd.CAP
    # YouTube stopped us after 1 went through: tomorrow aims for 1
    c = rd.record_cap(out, "2026-12-01", {"uploaded": [{}] * 1, "stopped": "YouTube daily upload limit"}, 20)
    assert c["target"] == 1 and rd.cap_target(out) == 1 and c["history"][-1]["hit_limit"] is True
    # it went up with no limit hit: back to the goal
    rd.record_cap(out, "2026-12-02", {"uploaded": [{}] * 1, "stopped": None}, 20)
    assert rd.cap_target(out) == rd.CAP
    # a limit hit above the goal never raises the target
    rd.record_cap(out, "2026-12-03", {"uploaded": [{}] * 12, "stopped": "YouTube daily upload limit"}, 20)
    assert rd.cap_target(out) == rd.CAP
    # an old cap.json holding 10 still yields CAP
    (out / "daily" / "cap.json").write_text(json.dumps({"target": 10, "history": json.loads((out / "daily" / "cap.json").read_text())["history"]}))
    assert rd.cap_target(out) == rd.CAP
    # sign-in failure tells us nothing about the limit
    rd.record_cap(out, "2026-12-04", {"uploaded": [], "stopped": "upload sign-in failed: x"}, 20)
    assert rd.cap_target(out) == rd.CAP
    assert [h["day"] for h in json.loads((out / "daily" / "cap.json").read_text())["history"]] == \
        ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]


# ------------------------------------------------------------------ GitHub Models backend

def _gh(text, finish="stop"):
    return FakeResp(200, {"choices": [{"finish_reason": finish, "message": {"content": text}}]})


def test_github_models_answer_first_and_token_in_header_only():
    s = FakeSession([_gh('{"a": 2}')])
    g = Gemini("", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0,
               gh_token="GHT")
    assert g.generate_json("hi", SIMPLE, system="be brief") == {"a": 2}
    method, url, headers, kw = s.sent[0]
    assert url == "https://models.github.ai/inference/chat/completions" and "GHT" not in url
    assert headers["Authorization"] == "Bearer GHT"
    assert kw["json"]["response_format"] == {"type": "json_object"}
    assert "JSON schema" in kw["json"]["messages"][0]["content"]


def test_github_models_fall_through_to_next_model_then_gemini():
    s = FakeSession([FakeResp(429, {"error": "UserByModelByDay"}), FakeResp(413, {"error": "tokens_limit_reached"}),
                     FakeResp(500, {}), FakeResp(500, {}), _answer('{"a": 5}')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0,
               gh_token="GHT")
    assert g.generate_json("hi", SIMPLE) == {"a": 5}
    assert [m["json"]["model"] for _, u, _, m in s.sent if "github" in u] == [
        "openai/gpt-4.1-mini", "openai/gpt-4.1", "openai/gpt-4o", "openai/gpt-4o"]
    assert "generativelanguage" in s.sent[-1][1]
    assert "openai/gpt-4.1-mini" in g._gh_dead          # daily allowance used up: not tried again this run


def test_github_models_bare_text_reply_is_not_an_answer():
    """The endpoint once answered every prompt with a bare 'OK' in text/plain: that must fall through to Gemini."""
    r = FakeResp(200, {}, headers={"content-type": "text/plain"})
    r.text = "OK\r\n"
    r.json = lambda: json.loads(r.text)
    s = FakeSession([r, r, r, _answer('{"a": 4}')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0,
               gh_token="GHT")
    assert g.generate_json("hi", SIMPLE) == {"a": 4}
    assert s.sent[0][2]["Accept"] == "application/json"


def test_github_models_takes_frames_as_images():
    s = FakeSession([_gh('{"a": 1}')])
    g = Gemini("", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0, gh_token="GHT")
    parts = [{"text": "t = 0.5 s"}, {"inline_data": {"mime_type": "image/jpeg", "data": "QUJD"}}, {"text": "go"}]
    assert g.generate_json(parts, SIMPLE) == {"a": 1}
    content = s.sent[0][3]["json"]["messages"][-1]["content"]
    assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,QUJD", "detail": "low"}}


def test_no_answer_within_the_hard_limit_counts_as_a_timeout():
    import threading
    gate = threading.Event()

    class Hang:
        def request(self, *a, **k):
            gate.wait(5)
            return _answer('{"a": 1}')
    g = Gemini("KEY", model="gemini-test-flash", session=Hang(), sleep=lambda x: None, clock=lambda: 0.0,
               min_interval=0, timeout=0.1, max_retries=1)
    with pytest.raises(GeminiError, match="gave up"):
        g.generate("hi")
    gate.set()


def test_search_uses_yahoo_then_bing_and_keeps_only_authoritative_pages():
    from daily.search import Searcher

    class R:
        def __init__(self, code, text):
            self.status_code, self.text = code, text

    class S:
        headers = {}

        def __init__(self):
            self.urls = []

        def get(self, url, timeout=None):
            self.urls.append(url)
            if "yahoo" in url and "sky" in url and "blue" in url and "scatter" not in url:
                return R(200, '<a href="https://r.search.yahoo.com/_ylt=x/RV=2/RE=1/RO=10/RU=https%3a%2f%2fwww.nasa.gov'
                              '%2fwhy-sky-blue%2f/RK=2/RS=y">a</a><a href="https://en.wikipedia.org/wiki/Sky">w</a>'
                              '<a href="https://www.nasa.gov/">home</a><a href="https://help.yahoo.com/x">h</a>')
            if "yahoo" in url:
                return R(429, "slow down")
            return R(200, '<li class="b_algo"><h2><a href="https://spaceplace.nasa.gov/blue-sky/en/#top">y</a></h2>')

    s = S()
    srch = Searcher(session=s, log=lambda *_: None)
    got = srch.find("Why is the sky blue?", "sky", "sunlight scatters off air molecules")
    assert got == ["https://www.nasa.gov/why-sky-blue/", "https://spaceplace.nasa.gov/blue-sky/en/"]
    assert "yahoo" in srch.dead and "Why+is+the+sky+blue" in s.urls[0]


def test_search_unwraps_bing_redirect_links():
    import base64
    from daily.search import _bing_links
    enc = base64.urlsafe_b64encode(b"https://www.usgs.gov/thunder").decode().rstrip("=")
    html = f'<h2><a target="_blank" href="https://www.bing.com/ck/a?!&amp;&amp;p=abc&amp;u=a1{enc}&amp;ntb=1">T</a></h2>'
    assert _bing_links(html) == ["https://www.usgs.gov/thunder"]


def test_search_keywords_drop_question_words():
    from daily.search import keywords
    assert keywords("Why do onions make you cry?") == "onions cry"


def test_topic_rebuilt_from_fetched_pages_when_writer_claims_fail():
    q = lambda c, quote: {"claim": c, "page": "P1", "quote": quote}
    ext = {"answer": q("Wind pushes floating ice panels, and the ice pushes the rocks.",
                       "When the ice breaks up in the sun, light winds push the floating ice panels, and the ice "
                       "pushes the rocks across the mud."),
           "facts": [q("Racetrack Playa is a dry lakebed in Death Valley.",
                       "Racetrack Playa is a dry lakebed in Death Valley National Park, California."),
                     q("Some rocks weigh up to 700 pounds.", "Some of the rocks on the playa weigh up to 700 pounds."),
                     q("Some rocks weigh up to 900 pounds.", "Some of the rocks on the playa weigh up to 700 pounds."),
                     q("Rain can form a shallow pond.", "In winter, rain can form a shallow pond only a few inches "
                       "deep, which freezes into thin sheets of ice at night."),
                     q("Made-up fact.", "This sentence is not on the page at all, anywhere."),
                     q("Same sentence twice.", "Racetrack Playa is a dry lakebed in Death Valley National Park, California.")]}
    gem = FakeGem(verdict_override={STONES["answer"]: ""}, extract=ext)
    res = factcheck.check_topic(gem, copy.deepcopy(STONES), FakeFetcher())
    assert not res["ok"] and "only 3" in res["reason"]          # 900 (number), made-up and repeat are dropped
    ext["facts"].append(q("Rocks move across the mud.", "When the ice breaks up in the sun, light winds push the "
                          "floating ice panels, and the ice pushes the rocks across the mud."))
    ext["facts"].append(q("Ice forms at night.", "In winter, rain can form a shallow pond only a few inches deep, "
                          "which freezes into thin sheets of ice at night."))
    res = factcheck.check_topic(FakeGem(verdict_override={STONES["answer"]: ""}, extract=ext), copy.deepcopy(STONES),
                                FakeFetcher())
    assert not res["ok"]                                         # both repeat a sentence already used
    ext["answer"]["quote"] = "This sentence is not on the page at all, anywhere."
    res = factcheck.check_topic(FakeGem(verdict_override={STONES["answer"]: ""}, extract=ext), copy.deepcopy(STONES),
                                FakeFetcher())
    assert not res["ok"] and "core answer not on the pages" in res["reason"]


def test_schema_too_complex_for_a_model_is_sent_in_the_instructions_instead():
    from daily.gemini import Gemini
    s = FakeSession([FakeResp(400, {"error": {"code": 400, "message": "The specified schema produces a constraint "
                                              "that has too many states for serving."}}), _answer('{"a": 7}')])
    g = Gemini("KEY", model="gemini-test-flash", session=s, sleep=lambda x: None, clock=lambda: 0.0, min_interval=0)
    assert g.generate_json("hi", SIMPLE, system="be brief") == {"a": 7}
    second = s.sent[1][3]["json"]
    assert "responseSchema" not in second["generationConfig"]
    assert "JSON schema" in second["systemInstruction"]["parts"][0]["text"]
    assert second["systemInstruction"]["parts"][0]["text"].startswith("be brief")


def test_stat_text_spacing():
    from topics.generic import stat_text
    assert stat_text("UP TO", "100", "CUBES") == "UP TO 100 CUBES"
    assert stat_text(">", "20", "MILES") == ">20 MILES"
    assert stat_text("$", "5", "") == "$5"
    assert stat_text("", "40", "%") == "40%"
    assert stat_text("", "700", " LB") == "700 LB"


def test_plan_asks_for_more_topics_when_too_few_pass(tmp_path, monkeypatch):
    seen = []
    rounds = [[copy.deepcopy(STONES)], [copy.deepcopy(ONIONS)], []]

    def fake_propose(gem, done, date, n=16, **kw):
        seen.append([d["question"] for d in done])
        return {"candidates": rounds[len(seen) - 1], "rejected": [], "search_urls": []}

    monkeypatch.setattr(run_daily.topics, "propose", fake_propose)
    gem = FakeGem(drafts={STONES["question"]: stones_draft(), ONIONS["question"]: onions_draft()})
    rec = run_daily.plan(dt.date(2026, 12, 1), "2026-12-01", 10, gem, FakeFetcher(), tmp_path, done=[], log=lambda *a: None, editor=PassEditor())
    assert len(rec["made"]) == 2 and len(seen) == 3
    assert STONES["question"] in seen[1] and ONIONS["question"] in seen[2]   # later rounds skip tried topics


def test_test_batch_does_not_block_the_real_run(tmp_path):
    d = dt.date(2026, 12, 1)
    assert run_daily.day_key(tmp_path, d, False) == "2026-12-01"
    (tmp_path / "daily" / "2026-12-01").mkdir(parents=True)
    (tmp_path / "daily" / "2026-12-01" / "plan.json").write_text(json.dumps({"test": True}))
    assert run_daily.day_key(tmp_path, d, False) == "2026-12-01b"     # the morning run still goes, in a new folder
    (tmp_path / "daily" / "2026-12-01b").mkdir()
    (tmp_path / "daily" / "2026-12-01b" / "plan.json").write_text(json.dumps({"status": "planned"}))
    assert run_daily.day_key(tmp_path, d, False) is None              # a real batch ran: skip
    assert run_daily.day_key(tmp_path, d, True) == "2026-12-01c"


def test_shorts_have_no_background_music(tmp_path, monkeypatch):
    """Owner's rule (Dec 2 2026): no music bed under a Short. With no voice, no sound effects and no outdoor
    scene, the mix must be pure silence (the old bed played the whole way through)."""
    import wave
    import numpy as np
    import make_short

    assert not hasattr(make_short, "music")

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop
    monkeypatch.setattr(make_short.subprocess, "run", stop)
    voice = np.zeros(make_short.SR * 2, np.float32)
    with pytest.raises(Stop):
        make_short.mix(voice, 2.0, [{"start": 0.0, "dur": 2.0, "painter": "generic"}], [], tmp_path)
    with wave.open(str(tmp_path / "mix_raw.wav")) as w:
        raw = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    assert raw.size and not raw.any()


def test_narration_speaks_whole_sentences_across_caption_lines():
    import make_short
    lines = ["For about fifty years, it wore three shades of brown.", "Darkest at the bottom,", "lightest at the top.",
             "Why?", "Gus Asks Why"]
    assert make_short.utterances(lines) == [[0], [1, 2], [3], [4]]
    assert make_short.pause_after("Why?") > make_short.pause_after("It rusts.") > make_short.pause_after("and so")


def test_learn_lessons_rank_public_shorts_by_watch_time():
    from daily import learn
    vids = [{"title": "A", "privacy": "public", "views": 998, "avg_view_pct": 40.0, "length_s": 50},
            {"title": "B", "privacy": "public", "views": 120, "avg_view_pct": 85.0, "length_s": 30},
            {"title": "C", "privacy": "private", "views": 0, "length_s": 40}]
    txt = learn.lessons(vids)
    assert txt.index("- B:") < txt.index("- A:") and "- C:" not in txt and 'Best so far: "B"' in txt
    assert learn.lessons([]) == ""


def test_crosspost_is_switched_off_by_default(monkeypatch, tmp_path):
    import importlib, sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parents[1] / "shorts"))
    cp = importlib.import_module("crosspost")
    monkeypatch.delenv("CROSSPOST_ENABLED", raising=False)
    monkeypatch.setenv("ALL_SECRETS", json.dumps({"META_PAGE_ID": "1", "META_PAGE_TOKEN": "t"}))
    called = []
    monkeypatch.setattr(cp, "facebook_reel", lambda *a: called.append(a))
    rec = tmp_path / "r.json"
    rec.write_text(json.dumps({"video_id": "x", "privacy": "public", "title": "t"}))
    assert cp.main([str(tmp_path / "v.mp4"), str(rec)]) == 0
    assert not called


def test_min_duration_padding_never_makes_a_one_second_silence(monkeypatch, tmp_path):
    import make_short, numpy as np
    monkeypatch.setattr(make_short.tts, "say", lambda text: np.zeros(int(make_short.SR * 1.0), dtype=np.float32))
    out = make_short.narrate({"scenes": [{"lines": ["Here it is."], "min_dur": 4.4}]}, tmp_path)
    sc = out[0][0] if isinstance(out, tuple) else out[0]
    assert sc["dur"] < 1.0 + 0.10 + 0.22 + 0.6 + 0.01


def test_two_source_mode_drops_a_fact_only_one_site_states(monkeypatch):
    from daily import factcheck as fc
    monkeypatch.setenv("DAILY_TWO_SOURCES", "1")
    page_a = fc.Page(url="https://www.nps.gov/a", final_url="https://www.nps.gov/a", title="A", text="The lake is 1943 feet deep. It formed long ago.")
    page_b = fc.Page(url="https://www.britannica.com/b", final_url="https://www.britannica.com/b", title="B", text="Crater Lake is 1943 feet deep.")
    pid = {"P1": page_a.url, "P2": page_b.url}
    pages = {page_a.url: page_a, page_b.url: page_b}
    ok = {"page2": "P2", "quote2": "Crater Lake is 1943 feet deep."}
    assert fc._second(ok, "The lake is 1943 feet deep.", page_a.url, pid, pages) == (page_b.url, None)
    same = {"page2": "P1", "quote2": "It formed long ago."}
    assert fc._second(same, "It formed long ago.", page_a.url, pid, pages)[1] == "second source is the same website"
    assert fc._second({}, "x", page_a.url, pid, pages)[1] == "only one source states it"


def test_interest_total_adds_the_four_meter_scores():
    from daily import topics
    assert topics.interest_total({"interest": {"surprise": 9, "curiosity_gap": 8, "visual_payoff": 8,
                                               "click_pull": 9}}) == 34
    assert topics.interest_total({}) == 0


def test_trends_rank_keeps_shorts_and_sorts_by_views_per_hour():
    from daily import trends
    now = dt.datetime(2026, 12, 2, 12, tzinfo=UTC)
    item = lambda i, views, hrs, dur: {"id": i, "contentDetails": {"duration": dur},
                                       "statistics": {"viewCount": str(views)},
                                       "snippet": {"title": i, "channelTitle": "c",
                                                   "publishedAt": (now - dt.timedelta(hours=hrs)).isoformat()}}
    rows = trends.rank([item("slow", 1000, 10, "PT40S"), item("fast", 900, 3, "PT55S"),
                        item("long", 99999, 1, "PT12M"), item("fast", 900, 3, "PT55S"),
                        item("रोटी का आविष्कार", 5000, 1, "PT30S")], now)
    assert [r["id"] for r in rows] == ["fast", "slow"]
    assert rows[0]["views_per_hour"] == 300
    assert "fast" in trends.hint({"windows": {"day": rows}})


def test_binge_links_each_short_to_the_one_published_before_it():
    from daily import binge
    pairs = binge.links([{"video_id": "b", "publish_at": "2026-12-07T00:00:00Z"},
                         {"video_id": "a", "publish_at": "2026-12-06T17:00:00Z"}], first="L")
    assert pairs == [("a", "L"), ("b", "a")]
    d = binge.with_link("Answer.\n\nWatch next: Old https://youtube.com/shorts/x", "Why?", "a")
    assert d == "Answer.\n\nWatch next: Why? https://youtube.com/shorts/a"


def test_a_loop_short_may_end_on_the_payoff_but_a_normal_one_needs_the_end_card():
    s = stones_script()
    loop = dict(s, end_style="loop", scenes=s["scenes"][:-1])
    assert lint.lint(loop, facts_for(STONES), None) == []
    assert any("end card" in p for p in lint.lint(dict(s, scenes=s["scenes"][:-1]), facts_for(STONES), None))


def test_picture_check_failure_blocks_before_gemini(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "picture_check",
                        lambda d, s: {"passed": False, "problems": ["scene 3 (g_labels) doesn't show what is said"]})
    s = stones_script()
    (tmp_path / f"{s['id']}.mp4").write_bytes(b"x")
    (tmp_path / "sync.json").write_text(json.dumps({"passed": True, "problems": []}))
    res = review.review(tmp_path, s, facts_for(STONES), FakeGem(review_answer=REVIEW_OK), run=_fake_run())
    assert res["passed"] is False and res["problems"][0].startswith("picture check:") and res["gemini"] is None


def test_picture_check_runs_fail_closed_without_model(tmp_path):
    s = stones_script()
    res = review.picture_check(tmp_path, s)                      # no timeline/model here: must fail, never pass
    assert res["passed"] is False and res["problems"]


def test_picture_script_checks_face_symbol_and_words():
    from daily import picture_check as PC
    sc = {"title": "Why don't roller coasters fall off the track?", "scenes": [
        {"painter": "g_labels", "emoji": "\U0001F608", "labels": ["X"], "lines": ["The first coasters were built."]},
        {"painter": "g_payoff", "emoji": "\U0001F504", "answer": "X", "lines": ["Centripetal force."]},
        {"painter": "g_loop", "mode": "seat", "shows": "riders pressed into seats", "lines": ["You get pressed in."]},
        {"painter": "g_loop", "mode": "seat", "shows": "a banana boat", "lines": ["Speed pins you."]},
    ]}
    probs = PC.script_problems(sc)
    assert any("scene 0" in p and "face" in p for p in probs)
    assert any("scene 1" in p and "symbol" in p for p in probs)
    assert not any("scene 2" in p for p in probs)
    assert any("scene 3" in p and "shares no word" in p for p in probs)


# ------------------------------------------------------------------ rule 23: pictures land with their words

def test_sync_matching_and_timing():
    import sync
    words = sync.word_times(["Scientists soaked hands for 30 minutes."], [1.0], [3.0])
    assert sync.spoken_at("30 MIN", words)[1] == "30"
    assert sync.spoken_at("12% FASTER", words) is None              # a number must be said as that number
    assert sync.spoken_at("SOAK", words)[1] == "soaked"
    assert sync.spoken_at("CUT", sync.word_times(["Cutting it."], [0], [1]))[1] == "cutting"
    assert sync.spoken_at("NERVES", sync.word_times(["Your nervous system."], [0], [1]))[1] == "nervous"
    t30 = sync.spoken_at("30", words)[0]
    assert 1.0 < t30 < 4.0
    ok = sync.check([{"scene": 2, "text": "30 MIN", "shown_at": t30 - 0.1, "word_at": t30}])
    early = sync.check([{"scene": 2, "text": "30 MIN", "shown_at": t30 - 1.5, "word_at": t30, "word": "30"}])
    unsaid = sync.check([{"scene": 2, "text": "NERVES", "shown_at": 0.3, "word_at": None}])
    assert ok["passed"] and not early["passed"] and not unsaid["passed"]


def test_lint_rejects_text_never_said_in_its_scene():
    s = stones_script()
    bad = json.loads(json.dumps(s))
    for sc in bad["scenes"]:
        if sc["painter"] == "g_gag":
            sc["stamp"] = "DANCE PARTY"
    assert any("rule 23" in p and "DANCE PARTY" in p for p in lint.lint(bad, facts_for(STONES), None))


def test_cue_waits_for_the_word():
    from types import SimpleNamespace
    from topics import generic
    sc = {"painter": "g_stat", "lines": ["But why bother?", "They soaked hands for 30 minutes."], "_k": 3}
    st = SimpleNamespace(sc=sc, sstart=[0.1, 1.5], t=0.0)
    sc["sdur"] = [1.2, 2.5]
    generic.SYNC_LOG.clear()
    t = generic.cue(st, "30", 0.4)                                   # planned at 0.4 s, the number comes later
    rec = generic.SYNC_LOG[-1]
    assert t > 2.0 and rec["word"] == "30" and rec["shown_at"] >= rec["word_at"] - 0.16


def test_review_blocks_a_render_without_a_passing_sync_record(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "picture_check", lambda d, s: {"passed": True, "problems": []})
    s = stones_script()
    (tmp_path / f"{s['id']}.mp4").write_bytes(b"x")
    res = review.review(tmp_path, s, facts_for(STONES), FakeGem(review_answer=REVIEW_OK), run=_fake_run())
    assert res["passed"] is False and any("sync.json" in p for p in res["problems"])
    (tmp_path / "sync.json").write_text(json.dumps({"passed": False, "problems": ['scene 4: "30 MIN" shows 1.5 s before "30" is said']}))
    res = review.review(tmp_path, s, facts_for(STONES), FakeGem(review_answer=REVIEW_OK), run=_fake_run())
    assert res["passed"] is False and any("rule 23" in p for p in res["problems"]) and res["gemini"] is None


def test_two_source_mode_searches_each_single_source_fact_for_a_second_site(monkeypatch):
    """Dec 3: every topic was dropped because only 1 or 2 pages were fetched; now each fact that only one
    website stated gets its own search, and the claims are checked again against the new pages too."""
    monkeypatch.setenv("DAILY_TWO_SOURCES", "1")
    asked, fetched = [], []

    class Fetch(FakeFetcher):
        def get(self, url):
            fetched.append(url)
            return super().get(url)

    def finder(claim, subject):
        asked.append(claim)
        return ["https://www.example.edu/extra"]

    res = factcheck.check_topic(FakeGem(), copy.deepcopy(STONES), Fetch(), finder=finder)
    assert asked, "no second-source search ran"
    assert "https://www.example.edu/extra" in fetched
    assert not res["ok"]                       # the fake pages state nothing twice: still fails closed
    monkeypatch.delenv("DAILY_TWO_SOURCES")
    asked.clear()
    factcheck.check_topic(FakeGem(), copy.deepcopy(STONES), FakeFetcher(), finder=finder)
    assert not asked                           # only in two-source batches


def test_wikipedia_refs_give_cited_authoritative_pages_never_wikipedia_itself():
    from daily import search

    class Resp:
        status_code = 200

        def json(self):
            return {"query": {"pages": [{"index": 1, "extlinks": [
                {"url": "https://en.wikipedia.org/wiki/Golf_ball"}, {"url": "http://www.nasa.gov/golf-ball-dimples"},
                {"url": "https://www.someblog.com/x"}, {"url": "https://www.britannica.com/sports/golf"}]}]}}

    class Sess:
        headers = {}

        def get(self, url, **kw):
            return Resp()

    s = search.Searcher(session=Sess(), log=lambda *_: None)
    refs = s.wiki_refs("golf ball")
    assert "https://www.nasa.gov/golf-ball-dimples" in refs and "https://www.britannica.com/sports/golf" in refs
    assert not any("wikipedia" in u or "someblog" in u for u in refs)
    assert s._rank(refs, "golf ball dimples")[0] == "https://www.nasa.gov/golf-ball-dimples"


def test_generate_json_drops_only_the_list_items_that_break_the_schema():
    from daily import gemini as g
    gem = g.Gemini.__new__(g.Gemini)
    schema = {"type": "object", "required": ["topics"], "properties": {"topics": {"type": "array", "items": {
        "type": "object", "required": ["t"], "properties": {"t": {"type": "string", "maxLength": 5}}}}}}
    gem.generate = lambda *a, **k: {"text": '{"topics": [{"t": "ok"}, {"t": "far too long"}, {"t": "fine"}]}',
                                    "grounding": []}
    assert gem.generate_json("x", schema, drop_bad="topics") == {"topics": [{"t": "ok"}, {"t": "fine"}]}
    with pytest.raises(g.GeminiError):
        gem.generate_json("x", schema)


def test_second_pass_finds_the_second_website_for_a_fact_one_site_confirmed(monkeypatch):
    from daily import factcheck as fc
    monkeypatch.setenv("DAILY_TWO_SOURCES", "1")
    a = fc.Page(url="https://www.nps.gov/a", final_url="https://www.nps.gov/a", title="A",
                text="Tiny muscles at the base of each hair pull the hair upright when you are cold.")
    b = fc.Page(url="https://www.nih.gov/b", final_url="https://www.nih.gov/b", title="B",
                text="When it is cold, tiny muscles at the base of each hair pull the hair upright.")
    pages = {a.url: a, b.url: b}
    claim = "Tiny muscles pull each hair upright when you are cold."
    res = {"ok": False, "reason": "only 0 supported facts (need 4)",
           "facts": [{"claim": "core", "quote": "q", "url": a.url, "core": True}],
           "dropped": [{"claim": claim, "core": False, "reason": "only one source states it",
                        "single": {"url": a.url, "quote": a.text}}]}

    class G:
        def generate_json(self, prompt, schema, **kw):
            assert schema is fc.SECOND_SCHEMA and "site: nih.gov" in prompt
            return {"matches": [{"id": "S0", "page": "P2", "quote": b.text},
                                {"id": "S0", "page": "P1", "quote": a.text}]}

    out = fc.second_pass(G(), res, pages)
    added = [f for f in out["facts"] if not f["core"]]
    assert added == [{"claim": claim, "quote": a.text, "url": a.url, "core": False, "url2": b.url}]
    assert out["dropped"] == [] and out["reason"] == "only 1 supported facts (need 4)"


def test_plan_stops_after_eight_failed_fact_checks_to_save_the_gemini_allowance(tmp_path, monkeypatch):
    calls = []

    def fake_propose(gem, done, date, n=16, **kw):
        calls.append(1)
        return {"candidates": [dict(copy.deepcopy(STONES), subject=f"s{len(calls)}-{i}", question=f"Why {len(calls)}-{i}?")
                               for i in range(6)], "rejected": [], "search_urls": []}

    checks = []

    def fake_check(gem, t, fetcher, extra_urls=(), finder=None, rescue=True):
        checks.append(t["subject"])
        return {"ok": False, "reason": "no source page could be fetched", "facts": [], "dropped": []}

    monkeypatch.setattr(run_daily.topics, "propose", fake_propose)
    monkeypatch.setattr(run_daily.factcheck, "check_topic", fake_check)
    rec = run_daily.plan(dt.date(2026, 12, 4), "2026-12-04", 6, FakeGem(), FakeFetcher(), tmp_path, done=[], log=lambda *a: None, editor=PassEditor())
    assert len(checks) == run_daily.STOP_AFTER_FAILS == 8      # 6 in round 1, 2 in round 2, then stop
    assert len(calls) == 2                                      # no third round of topic ideas
    assert rec["made"] == [] and rec["status_note"].startswith("stopped early")
    assert sum(c.get("outcome") == "not checked" for c in rec["candidates"]) == 4


def test_workflow_keeps_artifact_storage_free():
    """Artifact storage filling up blocked the 5 Dec 2026 run: short retention + cleanup step, enforced."""
    import glob, pathlib
    for f in glob.glob(".github/workflows/*.yml"):
        assert "retention-days: 30" not in pathlib.Path(f).read_text(), f
    wf = pathlib.Path(".github/workflows/daily_shorts.yml").read_text()
    assert "Free artifact storage" in wf and "actions: write" in wf


def test_no_retired_github_models_route_in_workflows():
    """GitHub Models was retired on 30 Jul 2026; the rival editor uses OPENAI_API_KEY or Gemini."""
    import glob, pathlib
    for f in glob.glob(".github/workflows/*.yml"):
        assert "GH_MODELS_TOKEN" not in pathlib.Path(f).read_text(), f


def test_factcheck_rescue_budget_skips_expensive_rebuild(monkeypatch):
    """Speed: past the day's rescue budget a failing topic is dropped after one check (gates never loosened)."""
    from daily import factcheck, run_daily
    calls = []
    monkeypatch.setattr(factcheck, "_verify", lambda *a, **k: (calls.append(1), {
        "ok": False, "reason": "core answer not supported", "facts": [], "dropped": [], "_pages": {"u": "p"}})[1])
    monkeypatch.setattr(factcheck, "extract_from_pages", lambda *a, **k: calls.append("rebuild") or
                        {"ok": False, "reason": "x", "facts": [], "dropped": []})
    res = factcheck.check_topic(None, {"question": "q"}, None, rescue=False)
    assert not res["ok"] and calls == [1] and "rescue budget" in res["reason"]
    calls.clear()
    factcheck.check_topic(None, {"question": "q"}, None, rescue=True)
    assert "rebuild" in calls
    assert 1 <= run_daily.RESCUE_MAX <= 8
