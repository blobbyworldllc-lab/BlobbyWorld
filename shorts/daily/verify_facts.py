"""Two-source fact check with no AI and no quota (owner's test, Dec 5 2026).

The Gemini free allowance ran out, so a hand-written Short carries its own fact file, researched before the
script was written: channel/scripts/<id>.facts.json, a list of
  {"claim": "...", "quote": "...", "url": "...", "quote2": "...", "url2": "...", "more": [{"url", "quote"}]}
On the GitHub runner this script fetches every page itself and checks, for every fact:
  - each quote really appears in its page (same normalising as factcheck.quote_in_page);
  - at least TWO of the sources pass, on two different websites (only authoritative sites: common.source_allowed
    plus channel/source_allowlist.json);
  - every number in the claim is in the first passing quote.
And for the script: every number the narration says is in some checked claim (a number with no source fails).
Fails closed: a page that can't be fetched counts as a missing source.

  python -m daily.verify_facts SCRIPT.json [FACTS.json] > facts.json      exit 0 = every fact holds up
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .common import numbers_in
from .factcheck import FetchError, Fetcher, _site, quote_in_page

SKIP = {"opener", "locator", "end"}


def sources(f: dict) -> list:
    out = []
    if f.get("url"):
        out.append((f["url"], f.get("quote", "")))
    if f.get("url2"):
        out.append((f["url2"], f.get("quote2", "")))
    for m in f.get("more") or []:
        out.append((m["url"], m.get("quote", "")))
    return out


def check(script: dict, facts: list, fetcher: Fetcher | None = None) -> dict:
    fe = fetcher or Fetcher()
    rows, probs, said = [], [], set()
    for i, f in enumerate(facts):
        ok_srcs, notes = [], []
        for url, quote in sources(f):
            try:
                page = fe.get(url)
            except FetchError as e:
                notes.append(f"{url}: {e}")
                continue
            if quote_in_page(quote, page):
                ok_srcs.append((url, quote))
            else:
                notes.append(f"{url}: quote not found on the page")
        sites = {_site(u) for u, _ in ok_srcs}
        nums_ok = bool(ok_srcs) and numbers_in(f["claim"]) <= numbers_in(ok_srcs[0][1])
        ok = len(sites) >= 2 and nums_ok
        if ok:
            said |= numbers_in(f["claim"])
        else:
            why = "fewer than 2 websites confirm it" if len(sites) < 2 else "a number in the claim is not in the quote"
            probs.append(f"fact {i + 1} ({f['claim'][:70]!r}): {why}")
        rows.append({"claim": f["claim"], "ok": ok, "confirmed_by": [u for u, _ in ok_srcs], "notes": notes})
    for k, sc in enumerate(script.get("scenes", [])):
        if sc.get("painter") in SKIP:
            continue
        for line in sc.get("lines", []):
            missing = numbers_in(line) - said
            if missing:
                probs.append(f"scene {k + 1}: narration says {sorted(missing)} but no checked fact has that number "
                             f"({line[:60]!r})")
    return {"passed": not probs, "problems": probs, "facts": rows, "checked": len(facts)}


def main(argv) -> int:
    sp = Path(argv[1])
    fp = Path(argv[2]) if len(argv) > 2 else sp.with_name(sp.name.replace(".json", ".facts.json"))
    try:
        script = json.loads(sp.read_text())
        facts = json.loads(fp.read_text())
        if not facts:
            raise ValueError("fact file is empty")
        res = check(script, facts)
    except Exception as e:                                   # fail closed
        res = {"passed": False, "problems": [f"fact check could not run: {type(e).__name__}: {str(e)[:300]}"]}
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
