"""Free web search for source pages when Gemini's Google Search grounding has no quota.

Asks Yahoo's results page (DuckDuckGo answers GitHub's runners with a bot check), then Bing's, and returns
result URLs that pass source_allowed. These are only candidates: factcheck still fetches every page and checks
each claim against the page text, so a bad result can only drop a topic, never let a wrong fact through.
"""

from __future__ import annotations

import base64
import re
from html import unescape
from urllib.parse import parse_qs, quote_plus, unquote, urlencode, urlparse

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


def _yahoo_links(html: str) -> list[str]:
    """Yahoo wraps results as r.search.yahoo.com/.../RU=<escaped url>/RK=...; unwrap, keep page order."""
    out = []
    for u in re.findall(r'href="(https?://[^"]+)"', html):
        u = unescape(u)
        m = re.search(r"/RU=([^/]+)/RK=", u)
        if m:
            u = unquote(m.group(1))
        elif "yahoo.com" in (urlparse(u).hostname or ""):
            continue
        out.append(u)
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


# Dec 3 probe: Yahoo and Bing answer GitHub's runners, but their top 10 for "golf ball dimples" or
# "goosebumps" holds no allowed site at all (shops, blogs, Wikipedia). Asking for trusted domains fixes that.
TRUSTED = "(site:.gov OR site:.edu OR site:si.edu OR site:britannica.com OR site:nationalgeographic.com)"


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
        self._wiki: dict[str, list[str]] = {}
        self.fails: dict[str, int] = {}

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
            self.fails[name] = self.fails.get(name, 0) + 1
            # Yahoo answers GitHub's runners with HTTP 500 now and then: give up only after 3 in a row
            if r.status_code in (202, 403, 429) or (r.status_code >= 500 and self.fails[name] >= 3):
                self.dead.add(name)
            return []
        self.fails[name] = 0
        links = parse(r.text)
        if not links:
            self.log(f"search {name}: no results parsed ({len(r.text)} bytes)")
        return links

    def wiki_refs(self, subject: str) -> list[str]:
        """The cited sources of Wikipedia's top articles on a subject, through its public API (no scraping,
        works from GitHub's runners when Yahoo and Bing don't). Wikipedia itself is never a source: only the
        cited pages that pass source_allowed are returned, and the fact check still reads each one."""
        if not subject:
            return []
        if subject in self._wiki:
            return self._wiki[subject]
        out: list[str] = []
        try:
            r = self.s.get("https://en.wikipedia.org/w/api.php?" + urlencode({
                "action": "query", "format": "json", "formatversion": "2", "generator": "search",
                "gsrsearch": subject, "gsrlimit": "2", "prop": "extlinks", "ellimit": "500"}), timeout=self.timeout)
            pages = ((r.json().get("query") or {}).get("pages") or []) if r.status_code == 200 else []
        except Exception as e:                 # never let the extra source list break a search
            self.log(f"search wikipedia refs: {type(e).__name__}")
            pages = []
        for pg in sorted(pages, key=lambda x: x.get("index", 9)):
            for el in pg.get("extlinks") or []:
                u = _clean((el.get("url") or el.get("*") or "").replace("http://", "https://", 1))
                if source_allowed(u) and u not in out and urlparse(u).path not in ("", "/"):
                    out.append(u)
        self._wiki[subject] = out
        return out

    @staticmethod
    def _rank(urls: list[str], text: str) -> list[str]:
        """Cited pages whose address shares words with the claim first (a Wikipedia article cites many)."""
        want = set(keywords(text, limit=12).split())
        score = lambda u: len(want & set(re.findall(r"[a-z0-9]+", urlparse(u).path.lower())))
        return sorted(urls, key=lambda u: -score(u))

    def find(self, question: str, subject: str = "", answer: str = "", limit: int = 5) -> list[str]:
        queries = [question.strip()]
        for q in (f"{keywords(subject, answer)} {TRUSTED}", f"{keywords(question)} {TRUSTED}",
                  keywords(subject, answer), (keywords(subject) + " facts").strip()):
            if q.strip() and q not in queries:
                queries.append(q)
        out: list[str] = []
        per_host: dict[str, int] = {}
        for q in queries:
            links = self._engine("yahoo", "https://search.yahoo.com/search?p=" + quote_plus(q), _yahoo_links)
            if len([u for u in links if source_allowed(u)]) < 2 and (q != question.strip() or "yahoo" in self.dead):
                links += self._engine("bing", "https://www.bing.com/search?count=20&q=" + quote_plus(q), _bing_links)
            for u in links:
                u = _clean(u)
                h = urlparse(u).hostname or ""
                if (not source_allowed(u) or u in out or "dictionary" in u or "thesaurus" in u
                        or urlparse(u).path in ("", "/") or per_host.get(h, 0) >= 2):
                    continue
                per_host[h] = per_host.get(h, 0) + 1
                out.append(u)
            if len(out) >= limit:
                break
        if len(out) < limit:
            for u in self._rank(self.wiki_refs(subject), " ".join((question, subject, answer))):
                if u not in out:
                    out.append(u)
                if len(out) >= limit:
                    break
        if not out:
            self.log(f"search: nothing on an allowed site for {queries}")
        return out[:limit]

    def for_claim(self, claim: str, subject: str = "", limit: int = 4) -> list[str]:
        """Pages that may state one fact, for a second source (two-source batches). Same allow list; the
        fact check still has to find the exact sentence on the page."""
        q = f"{keywords(subject, claim, limit=8)} {TRUSTED}"
        out: list[str] = []
        for name, url, parse in (("yahoo", "https://search.yahoo.com/search?p=", _yahoo_links),
                                 ("bing", "https://www.bing.com/search?count=20&q=", _bing_links)):
            for u in self._engine(name, url + quote_plus(q), parse):
                u = _clean(u)
                if source_allowed(u) and u not in out and urlparse(u).path not in ("", "/") \
                        and "dictionary" not in u and "thesaurus" not in u:
                    out.append(u)
            if len(out) >= limit:
                break
        for u in self._rank(self.wiki_refs(subject), claim):
            if len(out) >= limit + 2:
                break
            if u not in out:
                out.append(u)
        return out[:limit + 2]
