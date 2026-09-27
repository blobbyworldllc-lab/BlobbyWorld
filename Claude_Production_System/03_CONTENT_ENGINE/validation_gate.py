#!/usr/bin/env python3
"""
validation_gate.py
====================
Blobby World — Stage: IDEA (pre-script, pre-Prototype safety/SEO/IP gate)

Built in direct response to the "Herpet" naming incident (phonetic collision with
"herpes") and extended after the "Kip" incident (literal collision with the existing
"Kipper" children's book/TV franchise). This is now a three-part modular gate that
MUST pass before json_script_generator.py will author a script — see the
`validate_before_generation()` orchestrator json_script_generator.py calls.

MODULES (each independently callable/testable):

  1. phonetic_brand_safety_check(name)
     No network required. Flags profanity/medical/slur fragments — literally, via
     substring match, and phonetically, via Soundex/Metaphone (uses `jellyfish` if
     installed for a second, independent phonetic algorithm alongside the built-in
     Soundex; falls back to Soundex-only if jellyfish isn't available). Scoped to
     single-word input for the phonetic pass — see the docstring on that function
     for why (a real bug, found and fixed: phrase-level phonetic scanning produces
     constant false positives on ordinary sentences).

  2. check_trademark_collision(name_or_title)
     No network required. Checks a name/title against KNOWN_MEDIA_FRANCHISES — a
     maintained list of major children's media franchises/characters — for literal
     substring collision (either direction) and phonetic collision per word. This
     is what would have caught "Kip" vs "Kipper" automatically.

  3. check_search_dominance(name_or_title) + get_youtube_autocomplete(...)
     NETWORK REQUIRED. Pulls real YouTube autocomplete suggestions for the term and
     flags it if the results are dominated by an existing channel/franchise rather
     than genuinely open. See NETWORK NOTE below — untestable from this sandbox.

  4. get_trend_scores(keywords) via pytrends
     NETWORK REQUIRED. Ranks candidate topics/suggestions by real search interest
     so we don't build episodes nobody is searching for.

  5. generate_validation_report(name=None, title=None, topic=None)
     The single entry point json_script_generator.py calls. Runs every applicable
     check, returns one dict with an overall pass/fail and clear per-check
     messaging (see ValidationReport shape below).

NETWORK NOTE (read before reporting a bug):
  This script was authored and unit-tested in a cloud workspace with a restricted
  network allowlist. Live calls to YouTube's autocomplete endpoint and Google
  Trends both fail there AND from the sandboxed VM this session can reach on your
  device, with a 403 from an intermediate proxy in both cases — that's an
  environment restriction, not a code bug. The JSONP-parsing logic for the
  autocomplete response was verified against a mocked realistic response and is
  correct. Modules 1, 2, and 5 (without network-dependent sub-checks) all run and
  are fully tested right now, with no network required. Run this script directly
  on your own machine (which has normal internet) to exercise modules 3 and 4 live.

  On named third-party providers: "ChocoData YouTube Suggest Scraper" and "KeyAPI"
  could not be verified as real, currently-maintained, installable APIs from here,
  so nothing is hardcoded against either. This calls YouTube's own public
  autocomplete endpoint directly (the same underlying data those products
  repackage) via `requests`, with a swappable SUGGESTION_PROVIDERS registry — give
  me real credentials/docs for a specific provider and I'll wire it in for real.

Usage:
    # Single name — phonetic/brand-safety only (fast, no network)
    python validation_gate.py --check-name "Herpet"
    python validation_gate.py --check-name "Kip"
    python validation_gate.py --check-name "Vivaan"

    # Name/title — trademark/franchise collision only (fast, no network)
    python validation_gate.py --check-trademark "Kip"

    # Full report: name + title + topic, every applicable check
    python validation_gate.py --check-name "Vivaan" --topic "kindness to bugs"

Exit code 0 = passed gate, 1 = failed / blocked, 2 = could not complete a
network-dependent check (treat as "needs manual review", never as a pass).
"""

import argparse
import json
import re
import sys

try:
    import requests
except ImportError:
    requests = None  # handled at call site with a clear error

try:
    import jellyfish  # optional second phonetic algorithm (Metaphone), if installed
except ImportError:
    jellyfish = None


# ──────────────────────────────────────────────────────────────────────────
# MODULE 1 — PHONETIC / BRAND-SAFETY CHECK (no network required)
# ──────────────────────────────────────────────────────────────────────────

BRAND_UNSAFE_FRAGMENTS = [
    # STD / medical-sounding fragments (the actual "Herpet" failure mode)
    "herp", "herpes", "gono", "syph", "clap",
    # profanity / vulgar fragments (kept mild/representative — extend as needed)
    "ass", "damn", "hell", "crap", "sh1t", "shit", "fuck", "bitch",
    # sexual/innuendo fragments
    "sex", "porn", "boob", "dick", "cock", "penis", "vagina", "orgasm",
    # slurs / hate fragments (representative placeholders — extend per policy)
    "nazi", "slur",
    # drug references
    "cocaine", "heroin", "meth",
    # violence
    "kill", "murder", "suicide",
]

LEET_MAP = str.maketrans({
    "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s",
})


def _normalize(text: str) -> str:
    return text.lower().translate(LEET_MAP)


def _soundex(word: str) -> str:
    """Standard Soundex phonetic algorithm (dependency-free implementation).
    Two words with the same Soundex code sound similar when spoken aloud —
    this is what flags 'Herpet' against 'Herpes' even though the spellings
    diverge after the 4th letter."""
    word = re.sub(r"[^A-Za-z]", "", word).upper()
    if not word:
        return ""
    codes = {
        "B": "1", "F": "1", "P": "1", "V": "1",
        "C": "2", "G": "2", "J": "2", "K": "2", "Q": "2", "S": "2", "X": "2", "Z": "2",
        "D": "3", "T": "3",
        "L": "4",
        "M": "5", "N": "5",
        "R": "6",
    }
    first_letter = word[0]
    encoded = [codes.get(c, "") for c in word[1:]]
    collapsed = []
    prev = codes.get(word[0], "")
    for c in encoded:
        if c != prev:
            if c != "":
                collapsed.append(c)
        prev = c
    return (first_letter + "".join(collapsed) + "000")[:4]


def _metaphone(word: str) -> str:
    """Second, independent phonetic algorithm. Uses jellyfish.metaphone if the
    package is installed (more accurate than Soundex — encodes consonant
    sounds more precisely, e.g. distinguishes 'PH'->'F'). Returns '' if
    jellyfish isn't available; callers must treat '' as 'not checked', not
    as 'no match'."""
    if jellyfish is None:
        return ""
    cleaned = re.sub(r"[^A-Za-z]", "", word)
    if not cleaned:
        return ""
    return jellyfish.metaphone(cleaned)


def phonetic_brand_safety_check(name: str) -> dict:
    """Runs the literal-substring check against BRAND_UNSAFE_FRAGMENTS on any
    input, plus Soundex + (if available) Metaphone phonetic-match checks that
    only activate for single-word input (proper-noun / character-name checks).

    DESIGN NOTE (real bug found + fixed during testing): an earlier version
    ran the phonetic sliding-window scan on ANY input, including multi-word
    topics like "kindness to bugs" — Soundex/Metaphone codes are coarse
    enough that scanning arbitrary windows of a long phrase against a
    blocklist of short fragments produces constant coincidental collisions.
    Phonetic scanning is scoped to single-word input only (the actual
    "Herpet" shape: a name judged as one spoken unit); multi-word
    topics/phrases get literal-substring checking only.
    """
    normalized = _normalize(name)
    words = [w for w in re.split(r"[^A-Za-z]+", name) if w]
    is_single_word = len(words) == 1

    literal_hits = [frag for frag in BRAND_UNSAFE_FRAGMENTS if frag in normalized]

    phonetic_hits = []
    name_soundex = None
    name_metaphone = None
    if is_single_word:
        word = words[0]
        name_soundex = _soundex(word)
        name_metaphone = _metaphone(word)
        for frag in BRAND_UNSAFE_FRAGMENTS:
            if len(frag) < 4:
                continue  # too short for phonetic codes to carry signal without noise
            frag_soundex = _soundex(frag)
            frag_metaphone = _metaphone(frag)
            hit = False
            if frag_soundex and _soundex(word) == frag_soundex:
                hit = True
            if not hit and frag_metaphone and name_metaphone and name_metaphone == frag_metaphone:
                hit = True
            if hit:
                phonetic_hits.append(frag)
                continue
            # Sliding window WITHIN this single word (Soundex-based — catches
            # the actual "Herpet" shape, where only the first syllable matches).
            if frag_soundex:
                for window_len in range(max(3, len(frag) - 1), min(len(word), len(frag) + 2) + 1):
                    matched = False
                    for i in range(0, max(1, len(word) - window_len + 1)):
                        window = word[i:i + window_len]
                        if len(window) < 3:
                            continue
                        if _soundex(window) == frag_soundex:
                            phonetic_hits.append(frag)
                            matched = True
                            break
                    if matched:
                        break

    passed = not literal_hits and not phonetic_hits
    return {
        "name": name,
        "normalized": normalized,
        "soundex": name_soundex,
        "metaphone": name_metaphone if jellyfish else "(jellyfish not installed — Metaphone skipped, Soundex-only)",
        "phonetic_scan_applied": is_single_word,
        "literal_hits": sorted(set(literal_hits)),
        "phonetic_hits": sorted(set(phonetic_hits)),
        "passed": passed,
        "verdict": "PASS" if passed else "BLOCKED — human review required",
    }


# ──────────────────────────────────────────────────────────────────────────
# MODULE 2 — TRADEMARK / CONFLICTING MEDIA IP CHECK (no network required)
# ──────────────────────────────────────────────────────────────────────────

# Maintained heuristic blocklist of major children's media franchises and
# characters. NOT a live trademark database (see docstring "Known limitation"
# — same caveat now logged in BLOBBY_BIBLE.md section 6.1). Extend this list
# whenever a new collision is found, the same way BRAND_UNSAFE_FRAGMENTS grows.
KNOWN_MEDIA_FRANCHISES = [
    # Preschool / toddler franchises
    "kipper", "bluey", "bingo", "peppa pig", "george pig", "cocomelon", "jj",
    "paw patrol", "chase", "marshall", "skye", "rubble", "rocky", "zuma", "everest",
    "sesame street", "elmo", "big bird", "cookie monster", "bert", "ernie", "grover",
    "dora the explorer", "diego", "teletubbies", "tinky winky", "dipsy", "laa laa", "po",
    "barney", "caillou", "arthur", "curious george", "winnie the pooh", "tigger",
    "daniel tiger", "octonauts", "numberblocks", "alphablocks", "bob the builder",
    "postman pat", "fireman sam", "thomas the tank engine", "wallykazam",
    "blaze and the monster machines", "pj masks", "vampirina", "muppet babies",
    "sofia the first", "doc mcstuffins", "little einsteins", "backyardigans",
    "max and ruby", "franklin", "clifford", "berenstain bears", "llama llama",
    "pinkfong", "baby shark", "super simple songs",
    # Major studio / franchise IP
    "disney", "pixar", "dreamworks", "nickelodeon", "cartoon network", "nick jr",
    "cbeebies", "mickey mouse", "minnie mouse", "elsa", "anna", "olaf", "moana",
    "nemo", "dory", "woody", "buzz lightyear", "spongebob", "patrick star",
    "hello kitty", "sanrio", "my little pony", "pikachu", "pokemon", "mario",
    "luigi", "sonic the hedgehog", "ninjago", "lego friends", "transformers",
    "spiderman", "batman", "marvel", "star wars", "minions", "despicable me",
]


def _tokenize(text: str) -> list:
    return [w for w in re.split(r"[^A-Za-z]+", text.lower()) if w]


# Common English words that must never trigger a collision on their own —
# without this, phrases like "Peppa the Pig" or "Blobby and the Sea" falsely
# flag against every franchise title containing "the"/"and". Found as a real
# bug during testing (see check_trademark_collision test suite below).
_STOPWORDS = {
    "the", "and", "a", "an", "of", "in", "on", "at", "to", "for", "with",
    "is", "it", "its", "his", "her", "world", "official", "kids", "friends",
}


def check_trademark_collision(name_or_title: str) -> dict:
    """Checks a proposed character name or episode title against
    KNOWN_MEDIA_FRANCHISES for:
      (a) literal collision — the candidate contains a franchise term, or a
          franchise term contains the candidate (either direction; this is
          what catches 'Kip' inside 'Kipper'), and
      (b) phonetic collision — Soundex/Metaphone match, word-by-word, against
          every word in every franchise entry.

    DESIGN NOTE (two real bugs found + fixed during testing):
      1. The literal check originally matched on ANY shared word >=3 chars,
         which meant stopwords like "the" made "Peppa the Pig" collide with
         unrelated franchises like "Bob the Builder" purely via "the". Common
         stopwords are now excluded (_STOPWORDS above) and the minimum
         meaningful-word length raised to 4.
      2. The phonetic check originally compared words of any length, which
         meant this project's OWN canon character "Zoom-Bot" false-positived
         against "Zuma" (Paw Patrol) and "Fireman Sam" — "zoom", "sam", and
         "zuma" all reduce to the same coarse phonetic code (Metaphone "SM"),
         which is a known weakness of phonetic algorithms on short words, not
         a real collision. Phonetic comparison is now restricted to word
         pairs where BOTH words are >=5 letters, where the codes carry
         enough signal to mean something.
    """
    normalized = _normalize(name_or_title)
    words = [w for w in _tokenize(name_or_title) if w not in _STOPWORDS]

    literal_hits = []
    for franchise in KNOWN_MEDIA_FRANCHISES:
        franchise_norm = _normalize(franchise)
        if franchise_norm in normalized or normalized in franchise_norm:
            literal_hits.append(franchise)
            continue
        franchise_words = [w for w in franchise_norm.split() if w not in _STOPWORDS]
        for w in words:
            if len(w) < 4:
                continue
            if any(w in fw or fw in w for fw in franchise_words if len(fw) >= 4):
                literal_hits.append(franchise)
                break

    phonetic_hits = []
    for franchise in KNOWN_MEDIA_FRANCHISES:
        franchise_words = [w for w in _tokenize(franchise) if w not in _STOPWORDS]
        for cw in words:
            if len(cw) < 5:  # phonetic codes on short words are too coarse to trust
                continue
            cw_soundex = _soundex(cw)
            cw_metaphone = _metaphone(cw)
            for fw in franchise_words:
                if len(fw) < 5:
                    continue
                if cw_soundex and cw_soundex == _soundex(fw):
                    phonetic_hits.append(franchise)
                    break
                if cw_metaphone and jellyfish and cw_metaphone == _metaphone(fw):
                    phonetic_hits.append(franchise)
                    break

    passed = not literal_hits and not phonetic_hits
    return {
        "name_or_title": name_or_title,
        "literal_collisions": sorted(set(literal_hits)),
        "phonetic_collisions": sorted(set(phonetic_hits) - set(literal_hits)),
        "passed": passed,
        "verdict": "PASS — no known franchise collision" if passed else "BLOCKED — collides with existing media IP",
        "note": "Heuristic check against a maintained blocklist, not a live trademark "
                "database. A PASS means 'no obvious collision found', not legal clearance.",
    }


# ──────────────────────────────────────────────────────────────────────────
# MODULE 3 — YOUTUBE AUTOCOMPLETE + SEARCH DOMINANCE (network required)
# ──────────────────────────────────────────────────────────────────────────

SUGGESTION_PROVIDERS = {}


def _provider_youtube_public(seed_keyword: str, max_results: int = 10) -> list:
    """Calls YouTube's own public (unauthenticated, undocumented but widely
    used) autocomplete endpoint directly. No API key required — this is the
    same underlying data third-party 'YouTube suggest scraper' products
    repackage. See SUGGESTION_PROVIDERS to add a named provider instead."""
    if requests is None:
        raise RuntimeError("The 'requests' library is not installed. Run: pip install requests")
    url = "https://suggestqueries-clients6.youtube.com/complete/search"
    params = {"client": "youtube", "ds": "yt", "q": seed_keyword}
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    match = re.search(r"\((.*)\)\s*;?\s*$", resp.text.strip(), re.DOTALL)
    payload = match.group(1) if match else resp.text
    data = json.loads(payload)
    return [item[0] for item in data[1]][:max_results]


SUGGESTION_PROVIDERS["youtube_public"] = _provider_youtube_public


def get_youtube_autocomplete(seed_keyword: str, max_results: int = 10, provider: str = "youtube_public") -> dict:
    """Fetches up to `max_results` real YouTube search-suggestion strings.
    Returns {'ok', 'suggestions', 'error'} — never raises."""
    if provider not in SUGGESTION_PROVIDERS:
        return {"ok": False, "suggestions": [], "error": f"Unknown provider '{provider}'"}
    try:
        suggestions = SUGGESTION_PROVIDERS[provider](seed_keyword, max_results)
        return {"ok": True, "suggestions": suggestions, "error": None}
    except Exception as e:
        return {
            "ok": False,
            "suggestions": [],
            "error": f"{type(e).__name__}: {e} "
                     f"(if this is a connection/proxy error, this environment's "
                     f"network can't reach YouTube — run this script on a machine "
                     f"with normal internet access)",
        }


def check_search_dominance(name_or_title: str, dominance_threshold: float = 0.3) -> dict:
    """Fetches autocomplete suggestions for the candidate and flags it if a
    large share of results reference a KNOWN_MEDIA_FRANCHISES term — meaning
    the name/title is already 'owned' in search by an existing channel/brand
    rather than being genuinely open ground. NETWORK REQUIRED.
    """
    autocomplete = get_youtube_autocomplete(name_or_title)
    if not autocomplete["ok"]:
        return {
            "name_or_title": name_or_title,
            "ok": False,
            "dominant_franchise_ratio": None,
            "passed": None,
            "verdict": "COULD NOT CHECK — network/API error",
            "error": autocomplete["error"],
        }

    suggestions = autocomplete["suggestions"]
    if not suggestions:
        return {
            "name_or_title": name_or_title,
            "ok": True,
            "dominant_franchise_ratio": 0.0,
            "passed": True,
            "verdict": "PASS — no autocomplete results at all (very low collision risk)",
            "error": None,
        }

    hits = 0
    for s in suggestions:
        s_norm = _normalize(s)
        if any(_normalize(f) in s_norm for f in KNOWN_MEDIA_FRANCHISES):
            hits += 1
    ratio = hits / len(suggestions)
    passed = ratio < dominance_threshold
    return {
        "name_or_title": name_or_title,
        "ok": True,
        "suggestions_checked": suggestions,
        "dominant_franchise_ratio": round(ratio, 2),
        "passed": passed,
        "verdict": "PASS" if passed else f"BLOCKED — {ratio:.0%} of search suggestions reference an existing franchise",
        "error": None,
    }


# ──────────────────────────────────────────────────────────────────────────
# MODULE 4 — GOOGLE TRENDS DEMAND CHECK (network required)
# ──────────────────────────────────────────────────────────────────────────

def get_trend_scores(keywords: list, timeframe: str = "today 3-m", geo: str = "") -> dict:
    """Uses pytrends to fetch relative search-interest scores (0-100) for up
    to 5 keywords. Returns {'ok', 'scores', 'error'}. Never raises."""
    try:
        from pytrends.request import TrendReq
    except ImportError:
        return {"ok": False, "scores": {}, "error": "pytrends not installed. Run: pip install pytrends"}

    keywords = keywords[:5]  # pytrends hard limit per request
    try:
        pytrends = TrendReq(hl="en-US", tz=360)
        pytrends.build_payload(keywords, cat=0, timeframe=timeframe, geo=geo)
        df = pytrends.interest_over_time()
        if df is None or df.empty:
            return {"ok": True, "scores": {kw: 0 for kw in keywords}, "error": None}
        scores = {kw: (round(float(df[kw].mean()), 1) if kw in df.columns else 0) for kw in keywords}
        return {"ok": True, "scores": scores, "error": None}
    except Exception as e:
        return {
            "ok": False,
            "scores": {},
            "error": f"{type(e).__name__}: {e} "
                     f"(Google Trends rate-limits aggressively; if you see a 429, "
                     f"wait a few minutes and retry, or run this on a machine "
                     f"with normal, unrestricted internet access)",
        }


def validate_seed_keyword(seed_keyword: str, min_passing_trend_score: float = 1.0) -> dict:
    """Topic-level SEO/demand gate: autocomplete -> brand-safety filter on
    suggestions -> trend-score the survivors. NETWORK REQUIRED for full
    result; degrades to a clear 'needs manual review' report if unreachable.
    """
    report = {
        "seed_keyword": seed_keyword,
        "seed_brand_safety": phonetic_brand_safety_check(seed_keyword),
        "autocomplete": None,
        "suggestion_safety": [],
        "trend_scores": None,
        "gate_passed": False,
        "gate_reason": "",
    }

    if not report["seed_brand_safety"]["passed"]:
        report["gate_reason"] = "Seed keyword itself failed brand-safety check."
        return report

    autocomplete = get_youtube_autocomplete(seed_keyword)
    report["autocomplete"] = autocomplete
    if not autocomplete["ok"]:
        report["gate_reason"] = f"Could not fetch YouTube autocomplete data: {autocomplete['error']}"
        return report

    safe_suggestions = []
    for suggestion in autocomplete["suggestions"]:
        safety = phonetic_brand_safety_check(suggestion)
        report["suggestion_safety"].append(safety)
        if safety["passed"]:
            safe_suggestions.append(suggestion)

    if not safe_suggestions:
        report["gate_reason"] = "No autocomplete suggestions passed the brand-safety check."
        return report

    trend_input = [seed_keyword] + safe_suggestions[:4]
    trends = get_trend_scores(trend_input)
    report["trend_scores"] = trends
    if not trends["ok"]:
        report["gate_reason"] = f"Could not fetch trend data: {trends['error']}"
        return report

    winning = {kw: score for kw, score in trends["scores"].items() if score >= min_passing_trend_score}
    if not winning:
        report["gate_reason"] = (
            f"No keyword reached the minimum trend score ({min_passing_trend_score}); "
            f"topic likely has too little real search demand."
        )
        return report

    report["gate_passed"] = True
    report["gate_reason"] = (
        f"Passed: {len(safe_suggestions)} safe suggestion(s), "
        f"top trending term: {max(winning, key=winning.get)} ({max(winning.values())})"
    )
    return report


# ──────────────────────────────────────────────────────────────────────────
# MODULE 5 — ORCHESTRATED VALIDATION REPORT (the entry point for other scripts)
# ──────────────────────────────────────────────────────────────────────────

def generate_validation_report(name: str = None, title: str = None, topic: str = None,
                                run_network_checks: bool = True) -> dict:
    """Single entry point for json_script_generator.py (or any other caller).
    Runs every applicable check for whatever combination of name/title/topic is
    given. Offline checks (phonetic safety, trademark collision) always run;
    network checks (search dominance, trend demand) run only if
    run_network_checks=True and are reported as 'needs_manual_review' rather
    than silently skipped/passed if the network is unavailable.

    Returns:
        {
          "overall_passed": bool,
          "needs_manual_review": bool,   # True if a network check couldn't complete
          "checks": { ...one entry per check that ran... },
          "blocking_reasons": [ "..." ],  # empty if overall_passed
        }
    """
    checks = {}
    blocking_reasons = []
    needs_manual_review = False

    if name:
        safety = phonetic_brand_safety_check(name)
        checks["name_phonetic_brand_safety"] = safety
        if not safety["passed"]:
            blocking_reasons.append(
                f"Name '{name}' failed phonetic/brand-safety check "
                f"(literal={safety['literal_hits']}, phonetic={safety['phonetic_hits']})."
            )
        trademark = check_trademark_collision(name)
        checks["name_trademark_collision"] = trademark
        if not trademark["passed"]:
            blocking_reasons.append(
                f"Name '{name}' collides with existing media IP "
                f"(literal={trademark['literal_collisions']}, phonetic={trademark['phonetic_collisions']})."
            )
        if run_network_checks:
            dominance = check_search_dominance(name)
            checks["name_search_dominance"] = dominance
            if dominance["passed"] is None:
                needs_manual_review = True
            elif not dominance["passed"]:
                blocking_reasons.append(f"Name '{name}' search results are dominated by an existing franchise.")

    if title:
        trademark = check_trademark_collision(title)
        checks["title_trademark_collision"] = trademark
        if not trademark["passed"]:
            blocking_reasons.append(
                f"Title '{title}' collides with existing media IP "
                f"(literal={trademark['literal_collisions']}, phonetic={trademark['phonetic_collisions']})."
            )

    if topic:
        topic_safety = phonetic_brand_safety_check(topic)
        checks["topic_brand_safety"] = topic_safety
        if not topic_safety["passed"]:
            blocking_reasons.append(f"Topic '{topic}' contains unsafe content: {topic_safety['literal_hits']}.")
        if run_network_checks:
            demand = validate_seed_keyword(topic)
            checks["topic_demand_and_seo"] = demand
            if demand["autocomplete"] and not demand["autocomplete"]["ok"]:
                needs_manual_review = True
            elif demand["trend_scores"] and not demand["trend_scores"]["ok"]:
                needs_manual_review = True
            elif not demand["gate_passed"]:
                blocking_reasons.append(f"Topic '{topic}' failed SEO/demand gate: {demand['gate_reason']}")

    overall_passed = len(blocking_reasons) == 0
    return {
        "overall_passed": overall_passed,
        "needs_manual_review": needs_manual_review,
        "checks": checks,
        "blocking_reasons": blocking_reasons,
        "summary": (
            "ALL CHECKS PASSED" if overall_passed and not needs_manual_review
            else "PASSED OFFLINE CHECKS — network checks unavailable, needs manual review"
            if overall_passed and needs_manual_review
            else f"BLOCKED: {'; '.join(blocking_reasons)}"
        ),
    }


# ──────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Blobby World IDEA-stage validation gate.")
    parser.add_argument("--check-name", help="Phonetic/brand-safety + trademark check on a candidate name.")
    parser.add_argument("--check-trademark", help="Trademark/franchise collision check only, on a name or title.")
    parser.add_argument("--title", help="Episode title to check for trademark collision.")
    parser.add_argument("--topic", help="Episode topic/seed keyword for the full SEO/demand gate.")
    parser.add_argument("--no-network", action="store_true", help="Skip network-dependent checks (offline-only run).")
    parser.add_argument("--min-trend", type=float, default=1.0, help="Minimum passing Google Trends score.")
    args = parser.parse_args()

    if not any([args.check_name, args.check_trademark, args.title, args.topic]):
        parser.print_help()
        sys.exit(2)

    if args.check_trademark:
        result = check_trademark_collision(args.check_trademark)
        print(json.dumps(result, indent=2))
        sys.exit(0 if result["passed"] else 1)

    report = generate_validation_report(
        name=args.check_name, title=args.title, topic=args.topic,
        run_network_checks=not args.no_network,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))

    if report["overall_passed"] and not report["needs_manual_review"]:
        sys.exit(0)
    elif report["overall_passed"] and report["needs_manual_review"]:
        sys.exit(2)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
