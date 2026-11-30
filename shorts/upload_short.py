"""Upload a rendered Short to the Blobby World channel, PRIVATE only.

Owner's rules (BlobbyWorld pipeline/upload_policy.py): every upload goes up
private and made for kids; nothing here can make a video public. Going public
stays a separate, owner-approved step.

Usage: python shorts/upload_short.py REQUEST_JSON RENDER_DIR RECORD_DIR
  REQUEST_JSON  channel/uploads/<id>.json  {"id": "s001", "channel": "Blobby World"}
  RENDER_DIR    folder holding <id>/<id>.mp4 and <id>/metadata.json
  RECORD_DIR    folder where uploads/<id>.json records the result (skip if present)
Env: YT_TOKEN_JSON (authorized-user token JSON from the Blobby World sign-in)
"""
import json
import os
import sys
from pathlib import Path

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

PRIVACY = "private"


def status_block() -> dict:
    return {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": True,
            "containsSyntheticMedia": True}


def main(req_path: str, render_dir: str, record_dir: str) -> int:
    req = json.loads(Path(req_path).read_text())
    vid_id = req["id"]
    want_channel = req.get("channel", "Blobby World")
    record = Path(record_dir) / "uploads" / f"{vid_id}.json"
    if record.exists():
        print(f"{vid_id}: already uploaded ({json.loads(record.read_text()).get('video_id')}), skipping")
        return 0

    video = Path(render_dir) / vid_id / f"{vid_id}.mp4"
    meta = json.loads((Path(render_dir) / vid_id / "metadata.json").read_text())
    if not video.exists():
        print(f"missing render {video}")
        return 1

    info = json.loads(os.environ["YT_TOKEN_JSON"])
    creds = Credentials.from_authorized_user_info(info)
    if not creds.valid:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    me = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    names = [c["snippet"]["title"] for c in me]
    print("signed-in channel(s):", names)
    if not any(want_channel.lower().replace(" ", "") in n.lower().replace(" ", "") for n in names):
        print(f"refusing: token is not for {want_channel}")
        return 2

    desc = meta["description"].rstrip() + "\n\n#Shorts #WhyThough"
    body = {
        "snippet": {"title": meta["title"][:100], "description": desc,
                    "tags": meta.get("tags", []), "categoryId": "27"},
        "status": status_block(),
    }
    assert body["status"]["privacyStatus"] == "private"
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    video_id = response["id"]

    got = yt.videos().list(part="status,snippet", id=video_id).execute()["items"][0]
    st = got["status"]
    out = {"id": vid_id, "video_id": video_id, "channel": names,
           "title": got["snippet"]["title"], "privacy": st.get("privacyStatus"),
           "made_for_kids": st.get("madeForKids"), "upload_status": st.get("uploadStatus")}
    print(json.dumps(out, indent=1))
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(out, indent=1))
    return 0 if out["privacy"] == "private" else 3


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
