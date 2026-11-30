"""Shared constants and pure helpers for the daily Gus Asks Why pipeline (no network, no Gemini)."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
TOPICS_DONE = ROOT / "channel" / "topics_done.json"
CHANNEL = "Gus Asks Why"

CATEGORIES = {
    "places": "US & world places",
    "nature": "nature (geology, landscapes, oceans, plants)",
    "animals": "animals",
    "science": "everyday science",
    "words": "words & history",
    "engineering": "engineering & how things are built",
    "food": "food",
    "body": "the human body",
    "weather": "weather",
    "space": "space",
}

THEMES = ["sky", "ocean", "desert", "forest", "night", "lab", "city", "snow"]

# The channel opener, exactly as in every hand-made script (VIDEO_RULES.md rule 18).
OPENER = {"painter": "opener", "nocap": True, "min_dur": 4.0, "lead": 0.35,
          "lines": ["Gus Asks Why.", "Tiny questions, true answers."]}

FOOTER = "Animated with code. Narration is an AI voice. Emoji graphics: Twemoji, CC BY 4.0."
WORDS_PER_S = 2.6
MIN_S, MAX_S = 30.0, 58.0


# ------------------------------------------------------------------ authoritative sources

_BLOCKED_HOSTS = ("wikipedia.org", "wikimedia.org", "wikiwand.com", "youtube.com", "youtu.be", "facebook.com",
                  "instagram.com", "tiktok.com", "x.com", "twitter.com", "reddit.com", "quora.com", "medium.com",
                  "substack.com", "blogspot.com", "wordpress.com", "tumblr.com", "pinterest.com", "fandom.com",
                  "linkedin.com", "answers.com", "ehow.com", "wikihow.com", "buzzfeed.com", "listverse.com",
                  "mentalfloss.com", "howstuffworks.com", "thoughtco.com", "factslides.com", "funfacts",
                  "grokipedia.com", "vertexaisearch.cloud.google.com")
_SUFFIXES = (".gov", ".mil", ".edu", ".int", ".museum", ".ac.uk", ".gov.uk", ".nhs.uk", ".gc.ca", ".gov.au",
             ".edu.au", ".govt.nz", ".ac.nz", ".gouv.fr", ".gob.mx", ".gob.es", ".europa.eu", ".ac.jp", ".go.jp",
             ".gov.in", ".ac.in", ".edu.in", ".gov.sg", ".edu.sg", ".ac.za", ".gov.za", ".bund.de", ".admin.ch",
             ".gv.at", ".overheid.nl", ".gov.ie", ".gov.br", ".gob.cl")
_ALLOW = ("britannica.com", "si.edu", "smithsonianmag.com", "nationalgeographic.com", "nature.com",
          "science.org", "pnas.org", "plos.org", "doi.org", "sciencedirect.com", "springer.com", "wiley.com",
          "cambridge.org", "oup.com", "royalsocietypublishing.org", "agupubs.onlinelibrary.wiley.com",
          "ncbi.nlm.nih.gov", "who.int", "un.org", "unesco.org", "esa.int", "eso.org", "metoffice.gov.uk",
          "amnh.org", "fieldmuseum.org", "nhm.ac.uk", "sandiegozoo.org", "zoo.org", "mbayaq.org",
          "nationalzoo.si.edu", "exploratorium.edu", "loc.gov", "archives.gov", "merriam-webster.com",
          "etymonline.com", "oed.com", "rmets.org", "ametsoc.org", "audubon.org", "worldwildlife.org",
          "iucnredlist.org", "nasa.gov", "noaa.gov", "nps.gov", "usgs.gov", "nih.gov", "cdc.gov", "usda.gov",
          "fda.gov", "nist.gov", "energy.gov", "si.edu", "aquarium.org", "kew.org", "rhs.org.uk", "rbge.org.uk",
          "goldengate.org", "toureiffel.paris", "paris.fr", "mayoclinic.org", "clevelandclinic.org",
          "hopkinsmedicine.org", "britishmuseum.org", "metmuseum.org", "sciencemuseum.org.uk", "rmg.co.uk",
          "asce.org", "ieee.org", "acs.org", "aps.org", "rsc.org", "iop.org", "physics.org", "nsf.gov",
          "weather.gov", "jpl.nasa.gov", "spaceplace.nasa.gov", "planetary.org", "skyandtelescope.org",
          "scientificamerican.com", "newscientist.com", "acs.org", "foodsafety.gov", "eatright.org")
_KEYWORDS = ("museum", "zoo", "aquarium", "botanic", "observatory", "smithsonian")


def _extra_allow() -> tuple:
    f = ROOT / "channel" / "source_allowlist.json"
    try:
        return tuple(json.loads(f.read_text()).get("domains", []))
    except Exception:
        return ()


def host_of(url: str) -> str:
    h = (urlparse(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _match(host: str, dom: str) -> bool:
    return host == dom or host.endswith("." + dom)


def source_allowed(url: str) -> bool:
    """Authoritative sources only (.gov, .edu, museums, zoos, agencies, Britannica, journals). Never Wikipedia,
    blogs, content farms, YouTube or social media. https only."""
    p = urlparse(url)
    if p.scheme != "https" or not p.hostname:
        return False
    h = host_of(url)
    if any(_match(h, b) or b in h for b in _BLOCKED_HOSTS):
        return False
    if any(h.endswith(s) for s in _SUFFIXES):
        return True
    if any(_match(h, d) for d in _ALLOW + _extra_allow()):
        return True
    labels = h.split(".")[:-1]                       # e.g. sandiegozoo.org -> ["sandiegozoo"]
    return any(lab.endswith(k) or lab.startswith(k + "-") for lab in labels for k in _KEYWORDS)


# ------------------------------------------------------------------ text helpers

def norm_text(s: str) -> str:
    """Normalise for quote matching: NFKC, curly quotes/dashes to plain, lower case, collapsed whitespace."""
    s = unicodedata.normalize("NFKC", s or "")
    s = (s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
         .replace("–", "-").replace("—", "-").replace(" ", " ").replace("­", ""))
    return re.sub(r"\s+", " ", s).strip().lower()


_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}
_NUM_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def numbers_in(text: str) -> set[float]:
    """Every number stated in a text, digits ("1,200", "2.5", "1940s", "28th") or words ("seven hundred",
    "twenty-eight", "a million", "a dozen"). The lone word "one" (casual: "this one") is not counted."""
    out: set[float] = set()
    t = norm_text(text)
    for m in _NUM_RE.finditer(t):
        out.add(float(m.group(0).replace(",", "")))
    words = re.findall(r"[a-z]+", t.replace("-", " "))
    n = len(words)
    i = 0
    while i < n:
        w = words[i]
        nxt = words[i + 1] if i + 1 < n else ""
        if w == "dozen" or (w == "a" and nxt == "dozen"):
            out.add(12.0)
            i += 2 if w == "a" else 1
            continue
        if not (w in _UNITS or w in _TENS or w in _SCALES or (w == "a" and nxt in _SCALES)):
            i += 1
            continue
        total, cur, count, j = 0, 0, 0, i
        while j < n:
            x = words[j]
            after = words[j + 1] if j + 1 < n else ""
            if x == "a" and count == 0 and after in _SCALES:
                j += 1
                continue
            if x == "and" and count and (after in _UNITS or after in _TENS):
                j += 1
                continue
            if x in _UNITS:
                cur += _UNITS[x]
            elif x in _TENS:
                cur += _TENS[x]
            elif x == "hundred":
                cur = (cur or 1) * 100
            elif x in _SCALES:
                total += (cur or 1) * _SCALES[x]
                cur = 0
            else:
                break
            count += 1
            j += 1
        if count and not (count == 1 and words[i] == "one"):
            out.add(float(total + cur))
        i = max(j, i + 1)
    return out


def word_count(lines) -> int:
    return sum(len(str(l).split()) for l in lines)


def estimate_seconds(script: dict) -> float:
    """Narration estimate at ~2.6 words/s (hand-made Shorts measured 2.5-2.7 incl. pauses); the opener has a
    4 s floor."""
    total = 0.0
    for sc in script.get("scenes", []):
        s = word_count(sc.get("lines", [])) / WORDS_PER_S
        total += max(s, float(sc.get("min_dur", 0) or 0))
    return round(total, 1)


# ------------------------------------------------------------------ topics done

_STOP = set("why is are the a an so do does did how what who when where which was were of in on at to for and or "
            "it its it's their they them there this that these those be been by with from as into than then more "
            "most very really actually ever always never get got have has had can could would should not no all "
            "some every each any we our you your us".split())


def tokens(s: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9]+", norm_text(s)):
        if w in _STOP or len(w) < 2:
            continue
        if len(w) > 4 and w.endswith("es") and not w.endswith("ses"):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def is_near_duplicate(a: dict, b: dict) -> bool:
    """Same subject or near-same question. a/b: {"subject", "question"}."""
    sa, sb = tokens(a.get("subject", "")), tokens(b.get("subject", ""))
    if sa and sb and (sa <= sb or sb <= sa):
        return True
    shared = sa & sb
    if len(shared) >= 2 and len(shared) >= 0.6 * min(len(sa), len(sb)):
        return True
    qa, qb = tokens(a.get("question", "")) | sa, tokens(b.get("question", "")) | sb
    if qa and qb and len(qa & qb) / len(qa | qb) >= 0.5:
        return True
    return False


SEED_TOPICS = [
    ("North Carolina lighthouses", "Why is every North Carolina lighthouse dressed differently?", "places"),
    ("port and starboard", "Why do sailors say port and starboard, not left and right?", "words"),
    ("Golden Gate Bridge", "Why is San Francisco's Golden Gate Bridge orange, not gold?", "places"),
    ("Statue of Liberty", "Why is New York's Statue of Liberty green?", "science"),
    ("Eiffel Tower", "Why does Paris keep repainting the Eiffel Tower?", "engineering"),
    ("Pentagon", "Why does the Pentagon in Virginia have five sides?", "places"),
    ("Hawaiian islands", "Why are Hawaii's islands in a straight line?", "nature"),
    ("Old Faithful geyser", "How do rangers predict Old Faithful in Yellowstone?", "nature"),
    ("Death Valley sailing stones", "How do Death Valley's rocks move by themselves?", "nature"),
    ("Crater Lake", "Why is Oregon's Crater Lake so blue?", "nature"),
    ("flamingos", "Why are flamingos pink?", "animals"),
]


def load_done(path: Path = TOPICS_DONE) -> list[dict]:
    try:
        return json.loads(Path(path).read_text())["topics"]
    except FileNotFoundError:
        return [{"subject": s, "question": q, "category": c, "date": "2026-11-30", "id": None, "status": "made"}
                for s, q, c in SEED_TOPICS]


def save_done(items: list[dict], path: Path = TOPICS_DONE) -> None:
    Path(path).write_text(json.dumps({"topics": items}, indent=1, ensure_ascii=False) + "\n")
