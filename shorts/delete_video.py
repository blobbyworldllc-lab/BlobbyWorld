"""Delete ONE named video, only after the owner said yes to that exact video.

Usage: python shorts/delete_video.py REQUEST_JSON RECORD_DIR
  REQUEST_JSON  channel/deletes/<name>.json
                {"video_id": "...", "channel": "Blobby World", "title": "...", "approved": "<who/when>"}
It refuses unless the signed-in channel matches, the video is on that channel, its title
matches exactly and it is private. After deleting it checks the id no longer resolves.
"""
import json, os, sys
from pathlib import Path
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

sys.path.insert(0, str(Path(__file__).parent))
from upload_short import channel_creds, norm  # noqa: E402


def main(req_path, record_dir):
    req = json.loads(Path(req_path).read_text())
    record = Path(record_dir) / "deletes" / f"{Path(req_path).stem}.json"
    if record.exists():
        print("already handled:", record.read_text())
        return 0
    creds = channel_creds(req["channel"])
    if not creds.valid:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    me = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not any(norm(req["channel"]) in norm(c["snippet"]["title"]) for c in me):
        print("refusing: token is not for", req["channel"]); return 2
    my_ids = {c["id"] for c in me}
    items = yt.videos().list(part="snippet,status", id=req["video_id"]).execute().get("items", [])
    if not items:
        print("refusing: video not found on this channel"); return 3
    v = items[0]
    if v["snippet"]["channelId"] not in my_ids:
        print("refusing: video belongs to another channel"); return 4
    if v["snippet"]["title"] != req["title"]:
        print("refusing: title differs:", v["snippet"]["title"]); return 5
    if v["status"].get("privacyStatus") != "private":
        print("refusing: video is not private"); return 6
    yt.videos().delete(id=req["video_id"]).execute()
    import time
    gone = False
    for _ in range(12):  # YouTube can list a deleted video for a short while
        time.sleep(10)
        gone = not yt.videos().list(part="id", id=req["video_id"]).execute().get("items", [])
        if gone:
            break
    out = {"video_id": req["video_id"], "channel": [c["snippet"]["title"] for c in me],
           "title": req["title"], "deleted": gone}
    print(json.dumps(out, indent=1))
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(out, indent=1))
    return 0 if gone else 7


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
