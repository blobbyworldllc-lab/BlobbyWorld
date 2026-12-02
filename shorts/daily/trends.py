"""What is pulling views on YouTube right now in Gus Asks Why's lane (fact, curiosity and "why" Shorts).

Searches YouTube for Shorts-length videos published in the last day, week and month, sorted by views, reads their
view counts, and ranks them by views per hour since upload (the "view velocity"). The topic writer reads the top
titles as a hint of what people want to watch this week; the rows are also kept for the owner's report.

  python -m daily.trends --out channel/scripts/daily/trends.json     (writes trends.json and trends.md beside it)

Quota: 12 searches (100 units each) plus a few cheap video reads, about 1,300 of the project's 10,000 a day.
Fails soft: no file, or an empty one, just means the topic writer works without trend hints.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

QUERIES = ["why shorts", "did you know facts shorts", "history facts shorts", "science facts shorts"]
WINDOWS = {"day": 1, "week": 7, "month": 30}
MAX_SECONDS = 180


def _seconds(d: str) -> int:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m else 0


def rank(items: list[dict], now: dt.datetime) -> list[dict]:
    """Shorts only (3 min or less), views per hour since upload, best first, one row per video."""
    seen, rows = set(), []
    for v in items:
        vid = v.get("id")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        secs = _seconds(v.get("contentDetails", {}).get("duration", ""))
        if not 0 < secs <= MAX_SECONDS:
            continue
        sn, stats = v.get("snippet", {}), v.get("statistics", {})
        letters = [c for c in sn.get("title", "") if c.isalpha()]
        if letters and sum(c.isascii() for c in letters) / len(letters) < 0.8:
            continue                                      # English-language Shorts only (our audience)
        pub = dt.datetime.fromisoformat(sn.get("publishedAt", "").replace("Z", "+00:00"))
        hours = max((now - pub).total_seconds() / 3600, 1.0)
        views = int(stats.get("viewCount", 0) or 0)
        rows.append({"id": vid, "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""),
                     "published": sn.get("publishedAt", ""), "seconds": secs, "views": views,
                     "hours": round(hours, 1), "views_per_hour": round(views / hours)})
    return sorted(rows, key=lambda r: r["views_per_hour"], reverse=True)


def scan(yt, now: dt.datetime) -> dict:
    out = {"scanned_at": now.isoformat(timespec="seconds"), "queries": QUERIES, "windows": {}}
    for name, days in WINDOWS.items():
        after = (now - dt.timedelta(days=days)).isoformat(timespec="seconds").replace("+00:00", "Z")
        ids: list[str] = []
        for q in QUERIES:
            r = yt.search().list(part="id", q=q, type="video", videoDuration="short", order="viewCount",
                                 publishedAfter=after, regionCode="US", relevanceLanguage="en",
                                 maxResults=25).execute()
            ids += [i["id"]["videoId"] for i in r.get("items", []) if i.get("id", {}).get("videoId")]
        items: list[dict] = []
        uniq = list(dict.fromkeys(ids))
        for k in range(0, len(uniq), 50):
            items += yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(uniq[k:k + 50]),
                                      maxResults=50).execute().get("items", [])
        out["windows"][name] = rank(items, now)[:25]
    return out


def hint(data: dict, per_window: int = 8) -> str:
    """The lines the topic writer sees."""
    lines = []
    for name in WINDOWS:
        for r in (data.get("windows", {}).get(name) or [])[:per_window]:
            lines.append(f"- [{name}] {r['title']} ({r['views']:,} views, {r['views_per_hour']:,}/hour)")
    if not lines:
        return ""
    return ("TRENDING NOW on YouTube in our lane (Shorts by views per hour since upload). Use them only as a signal "
            "of which subjects and kinds of question people want this week; never copy a title, and still bring "
            "our own rare, double-sourced angle:\n" + "\n".join(lines))


def markdown(data: dict) -> str:
    md = [f"# Trending fact and why Shorts ({data.get('scanned_at', '')})", ""]
    for name in WINDOWS:
        md += [f"## Last {name}", "", "| Title | Channel | Views | Views per hour |", "|---|---|---|---|"]
        for r in (data.get("windows", {}).get(name) or [])[:15]:
            t = r["title"].replace("|", "/")
            md.append(f"| [{t}](https://youtube.com/shorts/{r['id']}) | {r['channel'].replace('|', '/')} "
                      f"| {r['views']:,} | {r['views_per_hour']:,} |")
        md.append("")
    return "\n".join(md) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from daily.learn import connect
    yt, _ = connect()
    data = scan(yt, dt.datetime.now(dt.timezone.utc))
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1) + "\n")
    p.with_suffix(".md").write_text(markdown(data))
    print(markdown(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
