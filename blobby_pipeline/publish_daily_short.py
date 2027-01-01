"""Daily hands-off Blobby World Short publisher.

Picks the next unposted routine-song topic from blobby_pipeline/routine_queue.json,
verifies technical quality with ffprobe, uploads to YouTube (@BLOBBYWORLDOFFICIAL),
cross-posts to Blobby World's own Buffer account (BUFFER_BLOBBY_TOKEN) when a public
media URL is provided, and updates blobby_pipeline/posted_history.json.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCRIPT_DIR = Path(__file__).resolve().parent
QUEUE_FILE = SCRIPT_DIR / "routine_queue.json"
HISTORY_FILE = SCRIPT_DIR / "posted_history.json"
TOKEN_FILE = SCRIPT_DIR / "token.json"

BUFFER_GQL = "https://api.buffer.com"


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def pick_next_topic() -> dict | None:
    queue = load_json(QUEUE_FILE, {"topics": []}).get("topics", [])
    history = load_json(HISTORY_FILE, {"posted": []})
    posted_slugs = {item.get("slug") for item in history.get("posted", [])}
    for topic in queue:
        if topic.get("slug") not in posted_slugs:
            return topic
    return None


def probe_video(video_path: Path) -> tuple[bool, str]:
    if not video_path.exists() or video_path.stat().st_size < 50_000:
        return False, f"Video missing or too small: {video_path}"
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video_path)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        return False, f"ffprobe failed: {proc.stderr[:200]}"
    info = json.loads(proc.stdout or "{}")
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    if not v:
        return False, "No video stream found"
    if not a:
        return False, "No audio stream found"
    if dur < 8.0:
        return False, f"Video too short ({dur:.1f}s < 8.0s)"
    return True, f"{v.get('width')}x{v.get('height')}, {dur:.1f}s, v={v.get('codec_name')}, a={a.get('codec_name')}"


def upload_youtube(video_path: Path, topic: dict, privacy: str = "public") -> dict:
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(f"Missing {TOKEN_FILE} (YOUTUBE_TOKEN_JSON secret not written)")
    creds = Credentials.from_authorized_user_file(
        str(TOKEN_FILE),
        ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"],
    )
    yt = build("youtube", "v3", credentials=creds)
    tags = topic.get("tags", [])
    hashtags = " ".join(f"#{t.replace(' ', '')}" for t in tags[:5])
    description = (
        f"{topic['idea']}\n\n"
        f"Sing, dance, and learn along with Mom, Viv, and the jelly blobs on Blobby World!\n\n"
        f"{hashtags} #BlobbyWorld #KidsSongs #Shorts"
    )
    body = {
        "snippet": {
            "title": topic["title"][:100],
            "description": description,
            "tags": tags,
            "categoryId": "27",  # Education
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": True,
        },
    }
    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
    resp = yt.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    vid = resp["id"]
    return {"video_id": vid, "url": f"https://www.youtube.com/shorts/{vid}", "title": body["snippet"]["title"]}


def buffer_crosspost(token: str, media_url: str, topic: dict) -> list[dict]:
    """Cross-post to every connected channel inside Blobby World's own Buffer account."""
    if not token or not media_url:
        return []
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    # Discover orgs & channels
    q_orgs = {"query": "{ account { organizations { id channels { id name service } } } }"}
    r = requests.post(BUFFER_GQL, headers=headers, json=q_orgs, timeout=30)
    r.raise_for_status()
    data = r.json()
    channels = []
    for org in ((data.get("data") or {}).get("account") or {}).get("organizations") or []:
        channels.extend(org.get("channels") or [])

    text = f"{topic['title']} — Sing along with Blobby World! #BlobbyWorld #KidsSongs #Shorts"
    results = []
    for ch in channels:
        service = (ch.get("service") or "").lower()
        if service not in ("instagram", "facebook", "tiktok", "twitter", "x", "pinterest"):
            continue
        meta = {}
        if service == "instagram":
            meta = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
        elif service == "facebook":
            meta = {"facebook": {"type": "reel"}}
        elif service == "pinterest":
            # Pinterest requires a boardId; skip cleanly if not configured
            results.append({"service": service, "channel": ch.get("name"), "status": "skipped_needs_board_id"})
            continue

        mutation = """
        mutation CreatePost($input: CreatePostInput!) {
          createPost(input: $input) {
            ... on PostActionSuccess { post { id status } }
            ... on MutationError { message }
          }
        }
        """
        inp = {
            "channelId": ch["id"],
            "text": text,
            "mode": "shareNow",
            "schedulingType": "automatic",
            "assets": {"videos": [{"url": media_url}]},
        }
        if meta:
            inp["metadata"] = meta
        try:
            pr = requests.post(BUFFER_GQL, headers=headers, json={"query": mutation, "variables": {"input": inp}}, timeout=30)
            results.append({"service": service, "channel": ch.get("name"), "http": pr.status_code, "resp": pr.json()})
        except Exception as exc:
            results.append({"service": service, "channel": ch.get("name"), "error": str(exc)})
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pick-only", action="store_true", help="Print next topic JSON and exit")
    ap.add_argument("--video", help="Path to rendered MP4")
    ap.add_argument("--slug", help="Topic slug to upload")
    ap.add_argument("--media-url", default="", help="Public HTTPS URL of MP4 (e.g. GitHub Release asset) for Buffer")
    ap.add_argument("--privacy", default="public", choices=["public", "private", "unlisted"])
    args = ap.parse_args()

    if args.pick_only:
        t = pick_next_topic()
        if not t:
            print(json.dumps({"done": True}))
            sys.exit(0)
        print(json.dumps(t))
        return

    queue = load_json(QUEUE_FILE, {"topics": []}).get("topics", [])
    topic = next((t for t in queue if t.get("slug") == args.slug), None) if args.slug else pick_next_topic()
    if not topic:
        print("No remaining topics in routine_queue.json.")
        sys.exit(0)

    vp = Path(args.video)
    ok, msg = probe_video(vp)
    if not ok:
        print(f"QA FAILED: {msg}", file=sys.stderr)
        sys.exit(1)
    print(f"TECH QA PASSED: {msg}")
    qa_script = SCRIPT_DIR.parent / "qa_video.py"
    if not qa_script.exists():
        print("BLOCKED: missing mandatory qa_video.py gate", file=sys.stderr)
        sys.exit(1)
    qa_env = {**os.environ}
    if not qa_env.get("GEMINI_API_KEYS") and qa_env.get("GEMINI_API_KEY"):
        qa_env["GEMINI_API_KEYS"] = qa_env["GEMINI_API_KEY"]
    qa_run = subprocess.run([sys.executable, str(qa_script), str(vp)], env=qa_env, capture_output=True, text=True)
    print(qa_run.stdout)
    if qa_run.returncode != 0:
        print(f"BLOCKED BY 9/10 MULTIMODAL QA GATE: {qa_run.stderr}", file=sys.stderr)
        sys.exit(1)

    yt_res = upload_youtube(vp, topic, privacy=args.privacy)
    print(f"YOUTUBE UPLOADED: {yt_res['url']}")

    buf_tok = os.environ.get("BUFFER_BLOBBY_TOKEN", "").strip()
    buf_res = buffer_crosspost(buf_tok, args.media_url.strip(), topic) if buf_tok and args.media_url else []
    if buf_res:
        print(f"BUFFER CROSSPOST: {json.dumps(buf_res)}")

    history = load_json(HISTORY_FILE, {"posted": []})
    history["posted"].append({
        "slug": topic["slug"],
        "title": yt_res["title"],
        "video_id": yt_res["video_id"],
        "url": yt_res["url"],
        "privacy": args.privacy,
        "posted_at": datetime.now(timezone.utc).isoformat(),
        "buffer": buf_res,
    })
    HISTORY_FILE.write_text(json.dumps(history, indent=2), encoding="utf-8")
    print(f"Recorded {topic['slug']} in {HISTORY_FILE}")


if __name__ == "__main__":
    main()
