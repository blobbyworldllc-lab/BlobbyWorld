"""Step 2: check every claim against the source page itself.

The code fetches each source URL (realistic browser UA, timeout, redirects followed, authoritative domain
re-checked after redirects), turns the HTML into readable text, then asks Gemini, claim by claim, whether the
fetched text supports it and to quote the supporting sentence. Code then confirms the quote really is in the
page text (normalised whitespace/case) and that every number in the claim is in the quote. Anything that
doesn't hold up is dropped. A topic is dropped when its core answer isn't supported or fewer than 4 facts
remain. Any Gemini error drops the topic (fail closed).
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser

import requests

from .common import norm_text, numbers_in, source_allowed, tokens

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
MAX_BYTES = 4_000_000
PAGE_BUDGET = 24_000           # characters of each page shown to Gemini
MIN_FACTS = 4


class FetchError(RuntimeError):
    pass


# ------------------------------------------------------------------ HTML -> text

_SKIP = {"script", "style", "noscript", "svg", "head", "nav", "footer", "header", "aside", "form", "iframe",
         "button", "select", "template", "canvas", "figure_svg"}
_BLOCK = {"p", "div", "section", "article", "main", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
          "tr", "td", "th", "table", "blockquote", "dd", "dt", "dl", "figcaption", "caption", "pre", "hr"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK:
            self.out.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if not self.skip:
            self.out.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    """Light HTML -> text: drops scripts, styles, nav, header, footer; one paragraph per line."""
    p = _Text()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    raw = unescape("".join(p.out))
    lines = [re.sub(r"[ \t\r\f\v ]+", " ", ln).strip() for ln in raw.split("\n")]
    text = "\n".join(ln for ln in lines if ln)
    return text, re.sub(r"\s+", " ", p.title).strip()


# ------------------------------------------------------------------ fetching

@dataclass
class Page:
    url: str
    final_url: str
    title: str
    text: str
    norm: str = field(repr=False, default="")

    def __post_init__(self):
        self.norm = norm_text(self.text)


class Fetcher:
    def __init__(self, session: requests.Session | None = None, timeout: float = 20):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                               "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5"})
        self.timeout = timeout
        self.cache: dict[str, Page | FetchError] = {}

    def get(self, url: str) -> Page:
        if url in self.cache:
            hit = self.cache[url]
            if isinstance(hit, FetchError):
                raise hit
            return hit
        try:
            page = self._get(url)
        except FetchError as e:
            self.cache[url] = e
            raise
        self.cache[url] = page
        return page

    def _get(self, url: str) -> Page:
        if not source_allowed(url):
            raise FetchError("not an authoritative source")
        try:
            r = self.s.get(url, timeout=self.timeout, allow_redirects=True, stream=True)
            body = r.raw.read(MAX_BYTES + 1, decode_content=True) if hasattr(r, "raw") and r.raw else r.content
        except requests.RequestException as e:
            raise FetchError(f"fetch failed: {type(e).__name__}")
        if r.status_code != 200:
            raise FetchError(f"HTTP {r.status_code}")
        if not source_allowed(r.url):
            raise FetchError(f"redirected off an authoritative site ({r.url})")
        if len(body) > MAX_BYTES:
            raise FetchError("page too large")
        ctype = r.headers.get("content-type", "").lower()
        if not any(x in ctype for x in ("text/html", "application/xhtml", "text/plain")):
            raise FetchError(f"unsupported content type {ctype or '?'}")
        enc = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else None
        try:
            html = body.decode(enc or "utf-8", errors="replace")
        except LookupError:
            html = body.decode("utf-8", errors="replace")
        if "text/plain" in ctype:
            text, title = html, ""
        else:
            text, title = html_to_text(html)
        if len(text) < 300:
            raise FetchError("page has too little readable text")
        return Page(url=url, final_url=r.url, title=title, text=text)


# ------------------------------------------------------------------ claim checking

VERDICT_SCHEMA = {
    "type": "object", "required": ["verdicts"],
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object", "required": ["id", "supported", "page", "quote"],
        "properties": {"id": {"type": "string"}, "supported": {"type": "boolean"},
                       "page": {"type": "string"}, "quote": {"type": "string"},
                       "page2": {"type": "string"}, "quote2": {"type": "string"},
                       "note": {"type": "string"}}}}},
}

CHECK_SYSTEM = """You are a strict fact checker. You judge ONLY from the page texts given to you, never from your
own knowledge. A claim is supported only when a page states it plainly, including every number, date and name in
the claim. Close is not enough: different numbers, a hedged source ("may", "some scientists think") for a claim
stated as certain, or a claim about a different thing all mean NOT supported."""

CHECK_PROMPT = """Topic question: {question}

PAGES
{pages}

CLAIMS
{claims}

For every claim id give: "supported" (true/false); "page" (the page id that supports it, e.g. "P1", or "" if
none); "quote": the single sentence from that page that supports it, copied EXACTLY character for character
from the page text above (no paraphrase, no ellipsis, no added words), or "" if not supported.
"page2" and "quote2": a SECOND page from a different website that also states the claim, with its exact
sentence, or "" if no other page states it.
Answer with JSON: {{"verdicts": [{{"id", "supported", "page", "quote", "page2", "quote2", "note"}}]}}."""


def excerpt(text: str, claims: list[str], budget: int = PAGE_BUDGET) -> str:
    """Whole page when it fits, else the paragraphs that share most words with the claims, in page order."""
    if len(text) <= budget:
        return text
    want = set().union(*(tokens(c) for c in claims)) if claims else set()
    paras = text.split("\n")
    scored = sorted(range(len(paras)), key=lambda i: -len(tokens(paras[i]) & want))
    keep, used = set(), 0
    for i in scored:
        if used + len(paras[i]) + 1 > budget:
            continue
        keep.add(i)
        used += len(paras[i]) + 1
    return "\n".join(paras[i] for i in sorted(keep))


def quote_in_page(quote: str, page: Page) -> bool:
    """The quote (or each part of it around an ellipsis) really appears in the page text, in order."""
    q = norm_text(quote).strip(' "\'')
    if len(q) < 20 or len(q.split()) < 4:
        return False
    parts = [x.strip(' "\'') for x in re.split(r"\.\.\.|…", q) if x.strip(' "\'')]
    pos = 0
    for part in parts:
        if len(part) < 12:
            return False
        i = page.norm.find(part, pos)
        if i < 0:
            return False
        pos = i + len(part)
    return True


EXTRACT_SCHEMA = {
    "type": "object", "required": ["answer", "facts"],
    "properties": {"answer": {"type": "object", "required": ["claim", "page", "quote"],
                              "properties": {"claim": {"type": "string"}, "page": {"type": "string"},
                                             "quote": {"type": "string"}}},
                   "facts": {"type": "array", "items": {
                       "type": "object", "required": ["claim", "page", "quote"],
                       "properties": {"claim": {"type": "string"}, "page": {"type": "string"},
                                      "quote": {"type": "string"}}}}},
}

EXTRACT_SYSTEM = """You write facts for a kids' science Short ONLY from the page texts given, never from your own
knowledge. Every claim must be plainly stated by one page, and you copy that page's supporting sentence exactly."""

EXTRACT_PROMPT = """Topic question: {question}

PAGES
{pages}

From these pages only:
- "answer": the core answer to the question in one or two plain sentences, with the page id ("P1"...) and the
  single sentence from that page that states it, copied EXACTLY character for character.
- "facts": 5 to 8 more short, surprising, kid-friendly facts about this subject, each with its page id and its
  exact supporting sentence. Keep every number exactly as the page writes it. No fact the pages don't state.
If the pages don't answer the question, give "answer" with an empty quote and no facts.
For each fact also give "page2"/"quote2": a second page from a different website stating it, or "".
Answer with JSON: {{"answer": {{"claim", "page", "quote"}}, "facts": [{{"claim", "page", "quote", "page2",
"quote2"}}]}}."""


def _checked(text: str, page_id: str, quote: str, pid: dict, pages: dict) -> str | None:
    """None when the claim holds up (quote really on that page, every number of the claim in the quote)."""
    if page_id not in pid:
        return "names no fetched page"
    if not quote_in_page(quote, pages[pid[page_id]]):
        return "quote not found in the page text"
    if not numbers_in(text) <= numbers_in(quote):
        return "a number in the claim is not in the quote"
    return None


def two_sources() -> bool:
    """Owner-requested strict mode for a batch: every non-core fact needs a second page on another website."""
    return os.environ.get("DAILY_TWO_SOURCES") == "1"


def _site(url: str) -> str:
    host = urlparse(url).netloc.lower().split(":")[0]
    parts = host.split(".")
    return ".".join(parts[-3:]) if len(parts) > 2 and parts[-2] in ("co", "gov", "ac", "edu", "org") else \
        ".".join(parts[-2:])


def _second(v: dict, text: str, first_url: str, pid: dict, pages: dict) -> tuple[str | None, str | None]:
    """(url2, None) when a second page on another site really states the claim, else (None, reason)."""
    p2, q2 = v.get("page2") or "", v.get("quote2") or ""
    if p2 not in pid:
        return None, "only one source states it"
    if _site(pid[p2]) == _site(first_url):
        return None, "second source is the same website"
    why = _checked(text, p2, q2, pid, pages)
    return (pid[p2], None) if why is None else (None, f"second source: {why}")


def extract_from_pages(gem, topic: dict, pages: dict[str, Page]) -> dict:
    """Second chance when the writer's own claims fail: rebuild the answer and facts from the fetched pages,
    each claim tied to an exact sentence that code finds on the page. Same thresholds, still fail closed."""
    pid = {f"P{i + 1}": u for i, u in enumerate(pages)}
    want = [topic["question"], topic.get("answer", ""), topic.get("subject", "")]
    page_block = "\n\n".join(f"[{k}] {u}\nTITLE: {pages[u].title}\nTEXT:\n{excerpt(pages[u].text, want)}"
                             for k, u in pid.items())
    res = gem.generate_json(EXTRACT_PROMPT.format(question=topic["question"], pages=page_block), EXTRACT_SCHEMA,
                            system=EXTRACT_SYSTEM, temperature=0.0)
    facts, dropped = [], []
    a = res.get("answer") or {}
    why = _checked(a.get("claim", ""), a.get("page", ""), a.get("quote", ""), pid, pages) if a.get("claim") else \
        "no answer on the pages"
    if why:
        dropped.append({"claim": a.get("claim", ""), "core": True, "reason": why})
    else:
        facts.append({"claim": a["claim"].strip(), "quote": a["quote"].strip(), "url": pid[a["page"]], "core": True})
    seen = {norm_text(f["quote"]) for f in facts}
    for f in res.get("facts") or []:
        why = _checked(f.get("claim", ""), f.get("page", ""), f.get("quote", ""), pid, pages)
        if not why and norm_text(f["quote"]) in seen:
            why = "same sentence as another fact"
        if why:
            dropped.append({"claim": f.get("claim", ""), "core": False, "reason": why})
            continue
        url2 = None
        if two_sources():
            url2, why = _second(f, f["claim"], pid[f["page"]], pid, pages)
            if why:
                dropped.append({"claim": f.get("claim", ""), "core": False, "reason": why,
                                "single": {"url": pid[f["page"]], "quote": f["quote"].strip()}})
                continue
        seen.add(norm_text(f["quote"]))
        facts.append({"claim": f["claim"].strip(), "quote": f["quote"].strip(), "url": pid[f["page"]], "core": False,
                      **({"url2": url2} if url2 else {})})
    n = sum(1 for f in facts if not f["core"])
    core_ok = any(f["core"] for f in facts)
    reason = "core answer not on the pages" if not core_ok else \
        f"only {n} supported facts (need {MIN_FACTS})" if n < MIN_FACTS else None
    out = {"ok": reason is None, "reason": reason, "facts": facts, "dropped": dropped, "rebuilt_from_pages": True}
    if core_ok:
        out["answer"] = next(f["claim"] for f in facts if f["core"])
    return out


SECOND_SCHEMA = {
    "type": "object", "required": ["matches"],
    "properties": {"matches": {"type": "array", "items": {
        "type": "object", "required": ["id", "page", "quote"],
        "properties": {"id": {"type": "string"}, "page": {"type": "string"}, "quote": {"type": "string"}}}}},
}

SECOND_PROMPT = """Each claim below is already confirmed by one website. For each claim, find a page from a
DIFFERENT website (the site is shown next to each page id) that states the same fact, and copy that page's
supporting sentence EXACTLY, character for character. Skip a claim when no other website states it; never use a
page from the claim's own site; never use your own knowledge.

PAGES
{pages}

CLAIMS
{claims}

Answer with JSON: {{"matches": [{{"id", "page", "quote"}}]}} (only claims you found a second website for)."""


def second_pass(gem, res: dict, pages: dict) -> dict:
    """Two-source batches: one focused call that looks for the second website of every fact one site confirmed
    (Dec 3: the first pass rarely filled its page2/quote2 fields, so 107 confirmed facts were dropped). Code
    still checks the quote is on that page, on another site, with every number of the claim."""
    single = [d for d in res.get("dropped", []) if d.get("single")]
    if not single or not pages:
        return res
    pid = {f"P{i + 1}": u for i, u in enumerate(pages)}
    page_block = "\n\n".join(f"[{k}] site: {_site(u)}\n{u}\nTEXT:\n{excerpt(pages[u].text, [d['claim'] for d in single])}"
                             for k, u in pid.items())
    claim_block = "\n".join(f"[S{i}] (site: {_site(d['single']['url'])}) {d['claim']}" for i, d in enumerate(single))
    try:
        out = gem.generate_json(SECOND_PROMPT.format(pages=page_block, claims=claim_block), SECOND_SCHEMA,
                                temperature=0.0)
    except Exception:
        return res
    promoted = set()
    for m in out.get("matches") or []:
        try:
            i = int(str(m.get("id", "")).lstrip("S"))
        except ValueError:
            continue
        if i in promoted or not 0 <= i < len(single):
            continue
        d = single[i]
        url2, why = _second({"page2": m.get("page", ""), "quote2": m.get("quote", "")}, d["claim"],
                            d["single"]["url"], pid, pages)
        if why:
            continue
        promoted.add(i)
        res["facts"].append({"claim": d["claim"].strip(), "quote": d["single"]["quote"], "url": d["single"]["url"],
                             "core": False, "url2": url2})
    if promoted:
        keep = [d for d in single if single.index(d) not in promoted]
        res["dropped"] = [d for d in res["dropped"] if not d.get("single")] + keep
        n = sum(1 for f in res["facts"] if not f["core"])
        if any(f["core"] for f in res["facts"]):
            res["ok"] = n >= MIN_FACTS
            res["reason"] = None if res["ok"] else f"only {n} supported facts (need {MIN_FACTS})"
            if res["ok"] and res.get("rebuilt_from_pages"):
                res["answer"] = next(f["claim"] for f in res["facts"] if f["core"])
    return res


SECOND_SOURCE_SEARCHES = 6     # facts per topic that get their own search for a second website


def _more_sources(res: dict, topic: dict, finder, have: set) -> list[str]:
    """Pages from a search on each fact that only one website stated (two-source batches)."""
    single = [d["claim"] for d in res.get("dropped", []) if d.get("reason") == "only one source states it"]
    more: list[str] = []
    for claim in single[:SECOND_SOURCE_SEARCHES]:
        try:
            found = finder(claim, topic.get("subject", ""))
        except Exception:
            continue
        more += [u for u in found if u not in have and u not in more]
    return more


def check_topic(gem, topic: dict, fetcher: Fetcher, extra_urls: list[str] = (), finder=None,
                rescue: bool = True) -> dict:
    """Returns {"ok", "reason", "facts": [supported], "dropped": [...], "pages": [...]}. Never raises for a
    single bad page; Gemini errors propagate (the caller drops the topic). When the writer's own claims fail
    but authoritative pages were fetched, the answer and facts are rebuilt from those pages (extract_from_pages)
    and "answer" in the result carries the new core answer."""
    res = _verify(gem, topic, fetcher, extra_urls)
    pages = res.pop("_pages", {})
    if not res["ok"] and not rescue:
        # Speed (5 Dec 2026): the rescue chain below costs up to 4 more model calls per failing topic and the
        # day's rescue budget is spent; the topic is dropped (never loosened: a rescue only re-checks harder).
        res["reason"] += " (no rescue: today's rescue budget is spent)"
        return res
    res["rescued"] = True
    if not res["ok"] and pages and finder is not None and two_sources():
        # Dec 3: the two-source rule dropped every topic because only 1 or 2 pages were fetched per topic.
        # Search each single-source fact on its own, then check the claims again against all the pages.
        more = _more_sources(res, topic, finder, set(pages))
        if more:
            res2 = _verify(gem, topic, fetcher, list(pages) + more, extra_cap=len(more) + 4)
            pages2 = res2.pop("_pages", {})
            if res2["ok"] or len(res2["facts"]) >= len(res["facts"]):
                res, pages = res2, pages2 or pages
    if not res["ok"] and pages and two_sources():
        res = second_pass(gem, res, pages)
    if res["ok"] or not pages:
        return res
    second = extract_from_pages(gem, topic, pages)
    if not second["ok"] and two_sources():
        second = second_pass(gem, second, pages)
    second.update(pages=list(pages), page_errors=res.get("page_errors", {}),
                  first_try={"reason": res["reason"], "dropped": res["dropped"]})
    if not second["ok"]:
        second["reason"] = f"{res['reason']}; rebuilt from pages: {second['reason']}"
    return second


def _verify(gem, topic: dict, fetcher: Fetcher, extra_urls: list[str] = (), extra_cap: int = 4) -> dict:
    dropped: list[dict] = []
    pages: dict[str, Page] = {}
    page_err: dict[str, str] = {}
    urls = []
    for f in topic["facts"]:
        for u in (f["url"], f.get("url2")):
            if u and u not in urls:
                urls.append(u)
    for u in urls:
        try:
            pages[u] = fetcher.get(u)
        except FetchError as e:
            page_err[u] = str(e)
    # extra pages Google Search showed the topic writer, when they are about this subject
    subj = tokens(topic.get("subject", ""))
    for u in extra_urls:
        if len(pages) >= len(urls) + extra_cap or u in pages:
            continue
        try:
            p = fetcher.get(u)
        except FetchError:
            continue
        if subj and len(subj & tokens(p.title + " " + p.text[:6000])) >= max(1, int(0.6 * len(subj) + 0.5)):
            pages[u] = p
    if not pages:
        return {"ok": False, "reason": "no source page could be fetched", "facts": [],
                "dropped": [{"claim": f["claim"], "reason": page_err.get(f["url"], "not fetched")}
                            for f in topic["facts"]], "pages": [], "page_errors": page_err}

    claims = [("C0", topic["answer"], True)] + [(f"C{i + 1}", f["claim"], False) for i, f in enumerate(topic["facts"])]
    pid = {f"P{i + 1}": u for i, u in enumerate(pages)}
    claim_texts = [c[1] for c in claims]
    page_block = "\n\n".join(f"[{k}] {u}\nTITLE: {pages[u].title}\nTEXT:\n{excerpt(pages[u].text, claim_texts)}"
                             for k, u in pid.items())
    claim_block = "\n".join(f"[{cid}] {txt}" for cid, txt, _ in claims)
    res = gem.generate_json(CHECK_PROMPT.format(question=topic["question"], pages=page_block, claims=claim_block),
                            VERDICT_SCHEMA, system=CHECK_SYSTEM, temperature=0.0)
    verdicts = {}
    for v in res["verdicts"]:
        verdicts.setdefault(v["id"], v)

    facts, core_ok = [], False
    for cid, text, core in claims:
        v = verdicts.get(cid)
        reason = None
        if v is None:
            reason = "no verdict"
        elif not v["supported"]:
            reason = "not supported by the fetched pages"
        elif v["page"] not in pid:
            reason = "verdict names no fetched page"
        else:
            page = pages[pid[v["page"]]]
            if not quote_in_page(v["quote"], page):
                reason = "quote not found in the page text"
            elif not numbers_in(text) <= numbers_in(v["quote"]):
                reason = "a number in the claim is not in the quote"
        url2 = None
        if not reason and not core and two_sources():
            url2, reason = _second(v, text, pid[v["page"]], pid, pages)
            if reason:
                dropped.append({"claim": text, "core": core, "reason": reason,
                                "single": {"url": pid[v["page"]], "quote": v["quote"].strip()}})
                continue
        if reason:
            dropped.append({"claim": text, "core": core, "reason": reason})
            continue
        if core:
            core_ok = True
        facts.append({"claim": text, "quote": v["quote"].strip(), "url": pid[v["page"]], "core": core,
                      **({"url2": url2} if url2 else {})})

    n_facts = sum(1 for f in facts if not f["core"])
    if not core_ok:
        reason = "core answer not supported"
    elif n_facts < MIN_FACTS:
        reason = f"only {n_facts} supported facts (need {MIN_FACTS})"
    else:
        reason = None
    return {"ok": reason is None, "reason": reason, "facts": facts, "dropped": dropped,
            "pages": list(pages), "page_errors": page_err, "_pages": pages}
