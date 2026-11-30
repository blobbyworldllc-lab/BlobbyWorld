"""Make ONE named video public, only after the owner said yes to that exact post.

Usage: python shorts/publish_video.py REQUEST_JSON RECORD_DIR
  REQUEST_JSON  channel/publish/<name>.json
                {"video_id": "...", "channel": "Gus Asks Why", "title": "...", "approved": "<who/when>"}
Refuses unless the signed-in channel matches, the video is on it and the title matches exactly.
Changes only privacyStatus (request "privacy": "public" by default, or "private"); title, description and tags stay as uploaded.
"""
import json, sys, time
from pathlib import Path
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

sys.path.insert(0, str(Path(__file__).parent))
from upload_short import channel_creds, norm  # noqa: E402


def main(req_path, record_dir):
    req = json.loads(Path(req_path).read_text())
    record = Path(record_dir) / "publish" / f"{Path(req_path).stem}.json"
    if record.exists():
        print("already handled:", record.read_text())
        return 0
    creds = channel_creds(req["channel"])
    if not creds.valid:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    me = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not any(norm(req["channel"]) == norm(c["snippet"]["title"]) for c in me):
        print("refusing: token is not for", req["channel"]); return 2
    items = yt.videos().list(part="snippet,status", id=req["video_id"]).execute().get("items", [])
    if not items or items[0]["snippet"]["channelId"] not in {c["id"] for c in me}:
        print("refusing: video not on this channel"); return 3
    v = items[0]
    if v["snippet"]["title"] != req["title"]:
        print("refusing: title differs:", v["snippet"]["title"]); return 4
    st = dict(v["status"])
    want = req.get("privacy", "public")
    if want not in ("public", "private"):
        print("refusing: privacy must be public or private"); return 6
    st["privacyStatus"] = want
    keep = {k: st[k] for k in ("privacyStatus", "selfDeclaredMadeForKids", "embeddable", "license",
                               "publicStatsViewable", "containsSyntheticMedia") if k in st}
    yt.videos().update(part="status", body={"id": req["video_id"], "status": keep}).execute()
    time.sleep(5)
    got = yt.videos().list(part="status", id=req["video_id"]).execute()["items"][0]["status"]
    out = {"video_id": req["video_id"], "channel": req["channel"], "title": req["title"],
           "privacy": got.get("privacyStatus"), "url": f"https://youtube.com/shorts/{req['video_id']}"}
    print(json.dumps(out, indent=1))
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(out, indent=1))
    return 0 if out["privacy"] == want else 5


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
