"""Will a topic pull views? Read-only YouTube check before a Short is written.

channel/topic_probe.json: {"topic": "...", "queries": ["...", ...], "ids": ["our video ids to read back"]}
For each query: Shorts (3 min or less) sorted by views, all time and the last 12 months, with views, age and
views per day. Also reads the given ids (our own Shorts) for a baseline. Writes topic_probe/<slug>.md and .json.
Quota: 100 units per search (2 per query) plus 1 per 50 video reads.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

from daily.trends import _seconds


def _rows(yt, ids, now):
    out = []
    for k in range(0, len(ids), 50):
        for v in yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(ids[k:k + 50])).execute().get("items", []):
            sn, st = v["snippet"], v.get("statistics", {})
            pub = dt.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            days = max((now - pub).total_seconds() / 86400, 0.04)
            views = int(st.get("viewCount", 0) or 0)
            out.append({"id": v["id"], "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""),
                        "published": sn["publishedAt"][:10], "seconds": _seconds(v["contentDetails"].get("duration", "")),
                        "views": views, "views_per_day": round(views / days)})
    return out


def main() -> int:
    from daily.learn import connect
    req = json.loads(Path(sys.argv[1]).read_text())
    yt, _ = connect()
    now = dt.datetime.now(dt.timezone.utc)
    res = {"topic": req["topic"], "checked_at": now.isoformat(timespec="seconds"), "queries": {}}
    for q in req["queries"]:
        res["queries"][q] = {}
        for win, after in (("all_time", None), ("last_12_months", now - dt.timedelta(days=365))):
            kw = dict(part="id", q=q, type="video", videoDuration="short", order="viewCount",
                      relevanceLanguage="en", maxResults=25)
            if after:
                kw["publishedAfter"] = after.isoformat(timespec="seconds").replace("+00:00", "Z")
            ids = [i["id"]["videoId"] for i in yt.search().list(**kw).execute().get("items", []) if i.get("id", {}).get("videoId")]
            rows = [r for r in _rows(yt, ids, now) if 0 < r["seconds"] <= 180]
            res["queries"][q][win] = sorted(rows, key=lambda r: r["views"], reverse=True)
    res["ours"] = _rows(yt, req.get("ids", []), now)
    slug = re.sub(r"[^a-z0-9]+", "_", req["topic"].lower()).strip("_")
    out = Path("topic_probe"); out.mkdir(exist_ok=True)
    (out / f"{slug}.json").write_text(json.dumps(res, indent=1) + "\n")
    md = [f"# Topic probe: {req['topic']} ({res['checked_at']})", ""]
    for q, wins in res["queries"].items():
        for win, rows in wins.items():
            md += [f"## '{q}' {win}", "", "| Views | Per day | Published | Title | Channel |", "|---|---|---|---|---|"]
            md += [f"| {r['views']:,} | {r['views_per_day']:,} | {r['published']} | [{r['title'].replace('|','/')}](https://youtube.com/shorts/{r['id']}) | {r['channel'].replace('|','/')} |" for r in rows[:15]]
            md.append("")
    md += ["## Our Shorts", "", "| Views | Per day | Published | Title |", "|---|---|---|---|"]
    md += [f"| {r['views']:,} | {r['views_per_day']:,} | {r['published']} | {r['title']} |" for r in res["ours"]]
    (out / f"{slug}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
