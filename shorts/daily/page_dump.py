"""Read-only: fetch source pages the way the fact checker does and save their text, so exact quotes can be
picked for a hand-written Short's facts file before the render run.

  python -m daily.page_dump channel/page_dump.json   -> page_dump/<n>.txt and page_dump/index.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .factcheck import FetchError, Fetcher


def main(argv) -> int:
    urls = json.loads(Path(argv[1]).read_text())["urls"]
    out = Path("page_dump"); out.mkdir(exist_ok=True)
    fe, idx = Fetcher(), ["| # | Result | URL |", "|---|---|---|"]
    for n, u in enumerate(urls, 1):
        try:
            p = fe.get(u)
            (out / f"{n:02d}.txt").write_text(f"URL: {u}\nTITLE: {p.title}\n\n{p.text}\n")
            idx.append(f"| {n:02d} | ok, {len(p.text):,} chars | {u} |")
        except FetchError as e:
            idx.append(f"| {n:02d} | FAILED: {e} | {u} |")
    (out / "index.md").write_text("\n".join(idx) + "\n")
    print("\n".join(idx))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
