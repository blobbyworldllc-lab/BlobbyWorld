"""Free web search for source pages when Gemini's Google Search grounding has no quota.

Asks DuckDuckGo's HTML page, then Bing's, for the topic question limited to authoritative sites, and returns
result URLs that pass source_allowed. These are only candidates: factcheck still fetches every page and checks
each claim against the page text, so a bad result can only drop a topic, never let a wrong fact through.
"""

from __future__ import annotations

import base64
import re
from html import unescape
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests

from .common import _STOP, source_allowed

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
_QSTOP = {"why", "how", "what", "does", "do", "is", "are", "can", "make", "makes", "get", "the", "a", "an"}


def keywords(*texts: str, limit: int = 6) -> str:
    """Search engines answer a bare 'why ...' question with dictionary pages for 'why'; plain keywords work."""
    out = []
    for t in texts:
        for w in re.findall(r"[A-Za-z0-9'-]+", t or ""):
            lw = w.lower().strip("'-")
            if len(lw) < 3 or lw in _QSTOP or lw in _STOP or lw in out:
                continue
            out.append(lw)
    return " ".join(out[:limit])


def _ddg_links(html: str) -> list[str]:
    out = []
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"', html):
        href = unescape(m.group(1))
        q = parse_qs(urlparse(href).query).get("uddg")
        out.append(unquote(q[0]) if q else href)
    return out


def _bing_target(href: str) -> str:
    """Bing wraps results as bing.com/ck/a?...&u=a1<base64 url>; unwrap to the real address."""
    p = urlparse(href)
    if p.hostname and p.hostname.endswith("bing.com") and p.path.startswith("/ck/"):
        u = parse_qs(p.query).get("u", [""])[0]
        if u.startswith("a1"):
            b = u[2:]
            try:
                return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8", "replace")
            except (ValueError, UnicodeError):
                return ""
    return href


def _bing_links(html: str) -> list[str]:
    hrefs = re.findall(r'<h2[^>]*>\s*<a[^>]+href="(https://[^"]+)"', html)
    return [t for t in (_bing_target(unescape(u)) for u in hrefs) if t]


def _clean(url: str) -> str:
    p = urlparse(url)
    return p._replace(fragment="").geturl()


class Searcher:
    def __init__(self, session: requests.Session | None = None, timeout: float = 15, log=print):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        self.timeout = timeout
        self.log = log
        self.dead: set[str] = set()       # an engine that blocked us is not asked again this run

    def _engine(self, name: str, url: str, parse) -> list[str]:
        if name in self.dead:
            return []
        try:
            r = self.s.get(url, timeout=self.timeout)
        except requests.RequestException as e:
            self.log(f"search {name}: {type(e).__name__}")
            return []
        if r.status_code != 200:
            self.log(f"search {name}: HTTP {r.status_code}")
            if r.status_code in (202, 403, 429):
                self.dead.add(name)
            return []
        links = parse(r.text)
        if not links:
            self.log(f"search {name}: no results parsed ({len(r.text)} bytes)")
        return links

    def find(self, question: str, subject: str = "", answer: str = "", limit: int = 5) -> list[str]:
        queries = []
        for q in (keywords(subject, answer), keywords(subject, question), (keywords(subject) + " facts").strip()):
            if q and q not in queries:
                queries.append(q)
        out: list[str] = []
        for q in queries[:3]:
            links = self._engine("duckduckgo", "https://html.duckduckgo.com/html/?q=" + quote_plus(q), _ddg_links)
            if len([u for u in links if source_allowed(u)]) < 2:
                links += self._engine("bing", "https://www.bing.com/search?count=20&q=" + quote_plus(q), _bing_links)
            for u in links:
                u = _clean(u)
                if source_allowed(u) and u not in out and "dictionary" not in u and "thesaurus" not in u:
                    out.append(u)
            if len(out) >= limit:
                break
        if not out:
            self.log(f"search: nothing on an allowed site for {queries[:3]}")
        return out[:limit]
