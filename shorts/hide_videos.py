"""Owner-approved one-off: set Shorts private and take them off YouTube's publish schedule.

  python shorts/hide_videos.py channel/hide_request.json RECORD_DIR   -> RECORD_DIR/hidden/<name>.json

Each item names a video and its exact title; a video whose title differs or that is not on the channel is left
as is. The status update omits publishAt, which clears any scheduled publish; the read-back confirms it.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_publish as sp  # noqa: E402


def hide(yt, ids: set, video_id: str, title: str) -> str:
    v = yt.videos().list(part="snippet,status", id=video_id).execute().get("items", [])
    if not v or v[0]["snippet"]["channelId"] not in ids:
        return "not found on this channel"
    if v[0]["snippet"]["title"] != title:
        return f"title differs ({v[0]['snippet']['title']!r}); left as is"
    st = v[0]["status"]
    if st.get("privacyStatus") == "private" and not st.get("publishAt"):
        return "already private, not scheduled"
    keep = {k: st[k] for k in ("selfDeclaredMadeForKids", "embeddable", "license", "publicStatsViewable",
                               "containsSyntheticMedia") if k in st}
    keep["privacyStatus"] = "private"
    yt.videos().update(part="status", body={"id": video_id, "status": keep}).execute()
    got = {}
    for _ in range(5):                      # the read-back can lag the update by a few seconds
        time.sleep(5)
        got = yt.videos().list(part="status", id=video_id).execute()["items"][0]["status"]
        if got.get("privacyStatus") == "private" and not got.get("publishAt"):
            return "private, not scheduled"
    return f"still {got.get('privacyStatus')} publishAt={got.get('publishAt')}"


def main(req_path: str, rec: str) -> int:
    req = json.loads(Path(req_path).read_text())
    yt, ids = sp.connect(req["channel"])
    out, bad = [], 0
    for it in req["items"]:
        try:
            res = hide(yt, ids, it["video_id"], it["title"])
        except Exception as e:              # noqa: BLE001
            res = f"FAILED: {e}"[:200]
        if not res.startswith(("private", "already")):
            bad += 1
        row = {**it, "result": res}
        print(json.dumps(row))
        out.append(row)
    d = Path(rec) / "hidden"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{req['name']}.json").write_text(json.dumps(out, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
