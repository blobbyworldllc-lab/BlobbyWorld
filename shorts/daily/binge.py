"""Binge flow for an owner batch, run after scheduling: every new Short's description gets a "Watch next" link to
the Short published just before it (the first one links to the channel's most-watched Short, the lighthouse), and
every new Short goes into the public playlist "Gus Asks Why: rare facts". YouTube's own "Related video" link can
only be set in YouTube Studio, not through the API, so the description link stands in for it.

  python -m daily.binge --day DAY --out pub       (reads and updates pub/daily/DAY/state.json)

Quota: about 100 units per Short (one description update, one playlist insert). Fails soft per Short.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

FIRST_LINK = "AQsK47D1n6U"          # lighthouse, the most-watched Short (1.1k views on Dec 2 2026)
PLAYLIST = "Gus Asks Why: rare facts"
MARK = "Watch next:"


def links(scheduled: list[dict], first: str = FIRST_LINK) -> list[tuple[str, str]]:
    """(video, video it should link to): each Short points at the one published just before it."""
    rows = sorted(scheduled, key=lambda r: r["publish_at"])
    out, prev = [], first
    for r in rows:
        out.append((r["video_id"], prev))
        prev = r["video_id"]
    return out


def with_link(description: str, title: str, vid: str) -> str:
    base = description.split("\n\n" + MARK)[0].rstrip()
    return f"{base}\n\n{MARK} {title} https://youtube.com/shorts/{vid}"


def playlist_id(yt) -> str:
    r = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute()
    for p in r.get("items", []):
        if p["snippet"]["title"] == PLAYLIST:
            return p["id"]
    body = {"snippet": {"title": PLAYLIST, "description": "Rare, true, double-checked answers to everyday whys."},
            "status": {"privacyStatus": "public"}}
    return yt.playlists().insert(part="snippet,status", body=body).execute()["id"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    sp = Path(a.out) / "daily" / a.day / "state.json"
    state = json.loads(sp.read_text())
    sched = state.get("scheduled") or []
    if not sched:
        print("nothing scheduled; no binge links")
        return 0
    from daily.learn import connect
    yt, _ = connect()
    pairs = links(sched)
    want = sorted({v for pair in pairs for v in pair})
    info = {v["id"]: v for v in yt.videos().list(part="snippet", id=",".join(want)).execute().get("items", [])}
    done = []
    try:
        pl = playlist_id(yt)
    except Exception as e:                       # noqa: BLE001
        pl = None
        print(f"playlist unavailable: {e}")
    for vid, prev in pairs:
        row = {"video_id": vid, "links_to": prev}
        try:
            sn = info[vid]["snippet"]
            body = {"id": vid, "snippet": {"title": sn["title"], "categoryId": sn.get("categoryId", "27"),
                                           "tags": sn.get("tags", []), "defaultLanguage": sn.get("defaultLanguage", "en"),
                                           "description": with_link(sn.get("description", ""),
                                                                    info[prev]["snippet"]["title"], prev)}}
            yt.videos().update(part="snippet", body=body).execute()
            row["link"] = "ok"
        except Exception as e:                   # noqa: BLE001
            row["link"] = f"failed: {str(e)[:150]}"
        if pl:
            try:
                yt.playlistItems().insert(part="snippet", body={"snippet": {
                    "playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
                row["playlist"] = "ok"
            except Exception as e:               # noqa: BLE001
                row["playlist"] = f"failed: {str(e)[:150]}"
        done.append(row)
        print(row)
    state["binge"] = {"playlist": pl, "playlist_title": PLAYLIST, "items": done}
    sp.write_text(json.dumps(state, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
