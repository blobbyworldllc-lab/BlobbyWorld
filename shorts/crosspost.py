"""Cross-post a published Gus Asks Why Short to the channel's own Facebook Page and Instagram account, through
Meta's official Graph API only (no browser automation, no posting into groups, no fake engagement).

SWITCHED OFF. It does nothing unless all of these hold:
  - env CROSSPOST_ENABLED=1 (no workflow sets it yet; the owner's yes turns it on)
  - ALL_SECRETS holds META_PAGE_ID, META_PAGE_TOKEN and, for Instagram, META_IG_USER_ID
  - the Short is already public on YouTube (its record says so)

  python shorts/crosspost.py VIDEO.mp4 RECORD.json     -> posts one Short as a Facebook Reel and an Instagram Reel

X is not wired: posting through X's API needs a developer account and may cost money, so it waits for the owner.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com/v21.0"


def secrets() -> dict:
    return json.loads(os.environ.get("ALL_SECRETS", "{}"))


def enabled(sec: dict) -> tuple[bool, str]:
    if os.environ.get("CROSSPOST_ENABLED") != "1":
        return False, "cross-posting is switched off"
    if not (sec.get("META_PAGE_ID") and sec.get("META_PAGE_TOKEN")):
        return False, "no Facebook Page token yet"
    return True, ""


def caption(rec: dict) -> str:
    title = rec.get("title", "")
    url = f"https://youtube.com/shorts/{rec['video_id']}" if rec.get("video_id") else ""
    return f"{title}\n\nFull answer on YouTube: {url}\n#GusAsksWhy #shorts".strip()


def facebook_reel(sec: dict, video: Path, text: str) -> str:
    page, tok = sec["META_PAGE_ID"], sec["META_PAGE_TOKEN"]
    start = requests.post(f"{GRAPH}/{page}/video_reels", data={"upload_phase": "start", "access_token": tok},
                          timeout=60).json()
    vid = start["video_id"]
    requests.post(start["upload_url"], headers={"Authorization": f"OAuth {tok}", "offset": "0",
                                                "file_size": str(video.stat().st_size)},
                  data=video.read_bytes(), timeout=600).raise_for_status()
    done = requests.post(f"{GRAPH}/{page}/video_reels",
                         data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                               "description": text, "access_token": tok}, timeout=60).json()
    if not done.get("success"):
        raise RuntimeError(f"Facebook reel not published: {done}")
    return vid


def instagram_reel(sec: dict, video: Path, text: str) -> str:
    ig, tok = sec["META_IG_USER_ID"], sec["META_PAGE_TOKEN"]
    c = requests.post(f"{GRAPH}/{ig}/media", data={"media_type": "REELS", "upload_type": "resumable",
                                                   "caption": text, "share_to_feed": "true", "access_token": tok},
                      timeout=60).json()
    cid = c["id"]
    requests.post(c["uri"], headers={"Authorization": f"OAuth {tok}", "offset": "0",
                                     "file_size": str(video.stat().st_size)},
                  data=video.read_bytes(), timeout=600).raise_for_status()
    for _ in range(40):                                   # Instagram processes the video before it can publish
        st = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code", "access_token": tok}, timeout=60).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram could not process the video: {st}")
        time.sleep(15)
    pub = requests.post(f"{GRAPH}/{ig}/media_publish", data={"creation_id": cid, "access_token": tok},
                        timeout=60).json()
    if "id" not in pub:
        raise RuntimeError(f"Instagram reel not published: {pub}")
    return pub["id"]


def main(argv: list[str]) -> int:
    video, rec = Path(argv[0]), json.loads(Path(argv[1]).read_text())
    sec = secrets()
    ok, why = enabled(sec)
    if not ok:
        print(f"skip cross-post: {why}")
        return 0
    if rec.get("privacy") != "public":
        print("skip cross-post: the Short is not public on YouTube yet")
        return 0
    text = caption(rec)
    out = {"facebook": facebook_reel(sec, video, text)}
    if sec.get("META_IG_USER_ID"):
        out["instagram"] = instagram_reel(sec, video, text)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
