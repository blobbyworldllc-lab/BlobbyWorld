"""Schedule an uploaded PRIVATE Short to go public at a set time (YouTube status.publishAt).

Used only by the daily pipeline (shorts/daily/run_daily.py) for Shorts whose lint, render and review all
passed; the caller re-checks that gate first. YouTube keeps the video private until publishAt, then makes it
public by itself. Refuses unless the signed-in channel matches, the video is on it, the title matches exactly
and the video is still private (never re-schedules a public video). Changes only the status block; keeps
made-for-kids false and the altered/synthetic-media disclosure on. Verifies the result by reading it back.

    publish_times(day, n, now)  -> n UTC datetimes spread 10:00-19:30 US Eastern (about every 63 minutes)
    schedule(yt, channel_ids, video_id, when, title) -> dict, or raises ScheduleError

CLI (manual use): python shorts/schedule_publish.py VIDEO_ID 2026-12-01T15:00:00Z "Exact title"
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
WINDOW = (dt.time(10, 0), dt.time(19, 30))
MIN_LEAD = dt.timedelta(minutes=20)       # never schedule closer than this to now
MIN_GAP = dt.timedelta(minutes=30)


class ScheduleError(RuntimeError):
    pass


def publish_times(day: dt.date, n: int, now: dt.datetime, window=WINDOW) -> list[dt.datetime]:
    """n publish times (aware, UTC) spread evenly from 10:00 to 19:30 US Eastern on `day`. Slots already past
    (or under 20 minutes away) slide later, keeping at least 30 minutes between Shorts."""
    if n <= 0:
        return []
    start = dt.datetime.combine(day, window[0], tzinfo=ET)
    end = dt.datetime.combine(day, window[1], tzinfo=ET)
    step = (end - start) / max(1, n - 1) if n > 1 else dt.timedelta(0)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    earliest = now + MIN_LEAD
    out, prev = [], None
    for i in range(n):
        t = start + step * i
        if t < earliest:
            t = earliest
        if prev is not None and t < prev + MIN_GAP:
            t = prev + MIN_GAP
        t = t.replace(second=0, microsecond=0)
        if t < earliest:
            t += dt.timedelta(minutes=1)
        out.append(t.astimezone(dt.timezone.utc))
        prev = t
    return out


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def connect(channel: str):
    """(yt, channel_ids) for the named channel, using upload_short's stored sign-in; refuses another channel."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from upload_short import channel_creds, norm

    creds = channel_creds(channel)
    if not creds.valid:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    me = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not any(norm(channel) == norm(c["snippet"]["title"]) for c in me):
        raise ScheduleError(f"token is not for {channel}")
    return yt, {c["id"] for c in me}


def schedule(yt, channel_ids: set, video_id: str, when: dt.datetime, title: str) -> dict:
    if when.tzinfo is None:
        raise ScheduleError("publish time must be timezone-aware")
    items = yt.videos().list(part="snippet,status", id=video_id).execute().get("items", [])
    if not items:
        raise ScheduleError("video not found")
    v = items[0]
    if v["snippet"].get("channelId") not in channel_ids:
        raise ScheduleError("video is not on this channel")
    if v["snippet"].get("title") != title:
        raise ScheduleError(f"title differs: {v['snippet'].get('title')!r}")
    st = dict(v.get("status", {}))
    if st.get("privacyStatus") != "private":
        raise ScheduleError(f"video is {st.get('privacyStatus')}, not private; not touching it")
    if st.get("madeForKids") or st.get("selfDeclaredMadeForKids"):
        raise ScheduleError("video is marked made for kids")
    body = {"privacyStatus": "private", "publishAt": iso(when), "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True}
    for k in ("embeddable", "license", "publicStatsViewable"):
        if k in st:
            body[k] = st[k]
    yt.videos().update(part="status", body={"id": video_id, "status": body}).execute()
    for _ in range(4):                      # the read-back can lag the update by a few seconds
        time.sleep(5)
        got = yt.videos().list(part="status", id=video_id).execute().get("items", [{}])[0].get("status", {})
        pa = got.get("publishAt")
        if pa:
            break
    if not pa or abs((parse_iso(pa) - when.astimezone(dt.timezone.utc)).total_seconds()) > 60:
        raise ScheduleError(f"publishAt did not stick (read back {pa!r}, status {got})")
    if got.get("privacyStatus") != "private":
        raise ScheduleError(f"unexpected privacy after update: {got.get('privacyStatus')}")
    return {"video_id": video_id, "publish_at": iso(when), "privacy": "private (scheduled)",
            "url": f"https://youtube.com/shorts/{video_id}"}


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    yt, ids = connect("Gus Asks Why")
    print(json.dumps(schedule(yt, ids, argv[0], parse_iso(argv[1]), argv[2]), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
