"""Change ONE named video's title, only after the owner said yes to that exact new title.

Usage: python shorts/retitle_video.py REQUEST_JSON RECORD_DIR
  REQUEST_JSON  channel/retitle/<name>.json
                {"video_id": "...", "channel": "Gus Asks Why", "old_title": "...", "new_title": "...", "approved": "..."}
Refuses unless the signed-in channel matches, the video is on it and its title is still old_title.
Only the title changes; description, tags, category and privacy stay as they are.
"""
import json, sys, time
from pathlib import Path
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

sys.path.insert(0, str(Path(__file__).parent))
from upload_short import channel_creds, norm  # noqa: E402


def main(req_path, record_dir):
    req = json.loads(Path(req_path).read_text())
    record = Path(record_dir) / "retitle" / f"{Path(req_path).stem}.json"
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
    sn = items[0]["snippet"]
    if sn["title"] != req["old_title"]:
        print("refusing: current title is", sn["title"]); return 4
    body = {"id": req["video_id"], "snippet": {k: sn[k] for k in ("title", "description", "tags", "categoryId",
                                                                 "defaultLanguage", "defaultAudioLanguage")
                                              if k in sn}}
    body["snippet"]["title"] = req["new_title"]
    yt.videos().update(part="snippet", body=body).execute()
    time.sleep(5)
    got = yt.videos().list(part="snippet,status", id=req["video_id"]).execute()["items"][0]
    out = {"video_id": req["video_id"], "channel": req["channel"], "title": got["snippet"]["title"],
           "description_unchanged": got["snippet"]["description"] == sn["description"],
           "tags_unchanged": got["snippet"].get("tags") == sn.get("tags"),
           "privacy": got["status"]["privacyStatus"]}
    print(json.dumps(out, indent=1))
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(out, indent=1))
    return 0 if out["title"] == req["new_title"] else 5


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
