"""Self-fixer: read how every Gus Asks Why Short is doing (YouTube Data + Analytics APIs) and turn it into
lessons the next batch's topic picker sees. Runs inside GitHub Actions (manual runs and the daily job), no AI
call needed: the numbers decide.

  python -m daily.learn fetch --out pub     -> pub/analytics/latest.json, pub/analytics/lessons.txt,
                                               pub/analytics/report.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

CHANNEL = "Gus Asks Why"
METRICS = "views,averageViewDuration,averageViewPercentage,likes,shares,subscribersGained"


def connect():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from upload_short import channel_creds
    creds = channel_creds(CHANNEL)
    if not creds.valid:
        creds.refresh(Request())
    return (build("youtube", "v3", credentials=creds, cache_discovery=False),
            build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False))


def _iso_seconds(d: str) -> int:
    import re
    m = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0) if m else 0


def videos(yt) -> list[dict]:
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
        ids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    out = []
    for k in range(0, len(ids), 50):
        r = yt.videos().list(part="snippet,statistics,status,contentDetails", id=",".join(ids[k:k + 50])).execute()
        for v in r["items"]:
            out.append({"video_id": v["id"], "title": v["snippet"]["title"],
                        "published": v["snippet"].get("publishedAt"), "privacy": v["status"]["privacyStatus"],
                        "length_s": _iso_seconds(v["contentDetails"].get("duration")),
                        "views": int(v["statistics"].get("viewCount", 0)),
                        "likes": int(v["statistics"].get("likeCount", 0)),
                        "comments": int(v["statistics"].get("commentCount", 0))})
    return out


def subscribers(yt) -> int | None:
    """Channel subscriber count (None when the channel hides it)."""
    st = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
    return None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0))


def write_goal(d: Path, vids: list[dict], subs: int | None, today: dt.date) -> dict:
    """goal.json (with history) and goal.md next to the lessons; see daily/goal.py."""
    from daily import goal
    from daily.common import load_done
    try:
        prev = json.loads((d / "goal.json").read_text())
    except (OSError, ValueError):
        prev = None
    snap = goal.snapshot(vids, subs, load_done(), today, prev)
    (d / "goal.json").write_text(json.dumps(snap, indent=1))
    (d / "goal.md").write_text(goal.markdown(snap))
    return snap


def analytics(ya, vids: list[dict], today: dt.date) -> None:
    start = (today - dt.timedelta(days=90)).isoformat()   # YPP counts 90 days
    end = today.isoformat()
    by_id = {v["video_id"]: v for v in vids}
    r = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, metrics=METRICS, dimensions="video",
                           sort="-views", maxResults=200).execute()
    cols = [c["name"] for c in r.get("columnHeaders", [])]
    for row in r.get("rows", []):
        d = dict(zip(cols, row))
        if d["video"] in by_id:
            by_id[d["video"]].update(avg_view_s=d["averageViewDuration"], avg_view_pct=d["averageViewPercentage"],
                                     shares=d["shares"], subs=d["subscribersGained"])
    for v in vids:
        if v["privacy"] != "public" or not v["views"]:
            continue
        for dim, key in (("insightTrafficSourceType", "traffic"), ("day", "by_day")):
            try:
                q = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, metrics="views",
                                       dimensions=dim, filters=f"video=={v['video_id']}").execute()
                v[key] = {row[0]: row[1] for row in q.get("rows", [])}
            except Exception as e:                       # analytics can lag a day or two for new videos
                v[key] = {"error": str(e)[:120]}


def lessons(vids: list[dict]) -> str:
    """Plain lines for the topic picker: what the best and worst public Shorts had in common."""
    pub = [v for v in vids if v["privacy"] == "public"]
    if not pub:
        return ""
    best = sorted(pub, key=lambda v: (v.get("avg_view_pct") or 0, v["views"]), reverse=True)
    lines = ["How our public Shorts are doing (views, average % watched); pick topics and hooks like the top ones:"]
    for v in best:
        lines.append(f"- {v['title']}: {v['views']} views, {v.get('avg_view_pct', '?')}% watched, "
                     f"{v['length_s']} s long")
    top = best[0]
    lines.append(f"Best so far: \"{top['title']}\". Shorter Shorts with a question a viewer already wonders about, "
                 "answered fast, keep people watching; avoid topics like the bottom of this list.")
    return "\n".join(lines)


def report(vids: list[dict]) -> str:
    rows = sorted(vids, key=lambda v: v["views"], reverse=True)
    md = ["| Short | Status | Views | Avg watched | Length | Main traffic |", "|---|---|---|---|---|---|"]
    for v in rows:
        tr = v.get("traffic") or {}
        tr = ", ".join(f"{k} {n}" for k, n in sorted(tr.items(), key=lambda x: -x[1] if isinstance(x[1], int) else 0)[:2]
                       if isinstance(n, int))
        md.append(f"| {v['title']} | {v['privacy']} | {v['views']} | {v.get('avg_view_pct', '-')}% | "
                  f"{v['length_s']} s | {tr or '-'} |")
    return "\n".join(md) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch"])
    ap.add_argument("--out", default="pub")
    a = ap.parse_args(argv)
    yt, ya = connect()
    vids = videos(yt)
    analytics(ya, vids, dt.date.today())
    try:
        subs = subscribers(yt)
    except Exception as e:                   # the goal still reports views; subscribers show as "?"
        print(f"subscriber count unavailable: {type(e).__name__}: {str(e)[:120]}")
        subs = None
    d = Path(a.out) / "analytics"
    d.mkdir(parents=True, exist_ok=True)
    (d / "latest.json").write_text(json.dumps({"at": dt.datetime.utcnow().isoformat(timespec="seconds"),
                                               "videos": vids}, indent=1))
    (d / "lessons.txt").write_text(lessons(vids))
    (d / "report.md").write_text(report(vids))
    print(report(vids))
    from daily import goal
    print(goal.markdown(write_goal(d, vids, subs, dt.date.today())))
    print(lessons(vids))
    return 0


if __name__ == "__main__":
    sys.exit(main())
