"""One-off check of where free source search works from GitHub's runners (python -m daily.probe).

Prints, for a few test subjects, each search site's HTTP status, how many links it gave and how many pass
source_allowed, plus the trusted sites' own search pages. Reads only; changes nothing."""
from __future__ import annotations

from urllib.parse import quote_plus

import requests

from .common import source_allowed
from .search import UA, Searcher, _bing_links, _yahoo_links

SUBJECTS = ["golf ball dimples", "goosebumps", "sea otters holding hands"]
SITE_SEARCH = {
    "loc": "https://www.loc.gov/search/?fo=json&q=",
    "medlineplus": "https://wsearch.nlm.nih.gov/ws/query?db=healthTopics&term=",
    "nasa_images": "https://images-api.nasa.gov/search?q=",
    "britannica": "https://www.britannica.com/search?query=",
    "duckduckgo_lite": "https://lite.duckduckgo.com/lite/?q=",
    "mojeek": "https://www.mojeek.com/search?q=",
    "brave": "https://search.brave.com/search?q=",
    "startpage": "https://www.startpage.com/do/search?q=",
}


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    for subj in SUBJECTS:
        for name, url, parse in (("yahoo", "https://search.yahoo.com/search?p=", _yahoo_links),
                                 ("bing", "https://www.bing.com/search?count=20&q=", _bing_links)):
            try:
                r = s.get(url + quote_plus(subj), timeout=15)
                links = parse(r.text) if r.status_code == 200 else []
                print(f"{subj} | {name}: HTTP {r.status_code}, {len(r.text)} bytes, {len(links)} links, "
                      f"{sum(source_allowed(u) for u in links)} allowed: {[u for u in links if source_allowed(u)][:3]}")
            except Exception as e:
                print(f"{subj} | {name}: {type(e).__name__}")
        srch = Searcher(log=print)
        print(f"{subj} | find: {srch.find('Why ' + subj + '?', subj, '')}")
        print(f"{subj} | for_claim: {srch.for_claim(subj + ' facts', subj)}")
        for name, url in SITE_SEARCH.items():
            try:
                r = s.get(url + quote_plus(subj), timeout=15)
                print(f"{subj} | {name}: HTTP {r.status_code}, {len(r.text)} bytes, https links: {r.text.count('https://')}")
            except Exception as e:
                print(f"{subj} | {name}: {type(e).__name__}")
    try:
        r = s.get("https://en.wikipedia.org/w/api.php?action=query&format=json&list=search&srsearch=goosebumps", timeout=15)
        print("wikipedia raw:", r.status_code, r.text[:300])
    except Exception as e:
        print("wikipedia raw:", type(e).__name__)


if __name__ == "__main__":
    main()
