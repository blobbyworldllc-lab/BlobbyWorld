import os
import sys
import json
import time
from pathlib import Path
from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
ENV_PATH = PROJECT_ROOT / "blobby_pipeline" / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)

TOKEN_PATH = PROJECT_ROOT / "blobby_pipeline" / "token.json"
VIDEO_PATH = PROJECT_ROOT / "output" / "Episode 6" / "BlobbyWorld_Episode6_DisneyMaster_1080p.mp4"
PACKAGE_PATH = PROJECT_ROOT / "output" / "Episode 6" / "upload_package.json"
THUMBNAIL_PATH = PROJECT_ROOT / "output" / "Episode 6" / "thumbnail.jpg"

def upload():
    print(f"Checking credentials at {TOKEN_PATH}...")
    if not TOKEN_PATH.exists():
        print(f"Error: {TOKEN_PATH} not found. Please authenticate first.")
        sys.exit(1)

    creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), [
        'https://www.googleapis.com/auth/youtube.upload',
        'https://www.googleapis.com/auth/youtube'
    ])
    
    youtube = build('youtube', 'v3', credentials=creds)

    # Load package metadata
    with open(PACKAGE_PATH, "r", encoding="utf-8") as f:
        pkg = json.load(f)

    title = pkg.get("title")
    description = pkg.get("description")
    tags = pkg.get("tags")
    category_id = pkg.get("categoryId", "27")

    body = {
        'snippet': {
            'title': title,
            'description': description,
            'tags': tags,
            'categoryId': category_id
        },
        'status': {
            'privacyStatus': 'private',  # owner's rule: uploads private, see pipeline/upload_policy.py
            'selfDeclaredMadeForKids': True  # always made for kids
        }
    }

    print(f"[*] Starting YouTube upload:")
    print(f"    Title: {title}")
    print(f"    Video: {VIDEO_PATH} ({VIDEO_PATH.stat().st_size / (1024*1024):.2f} MB)")
    print(f"    Thumbnail: {THUMBNAIL_PATH}")

    media = MediaFileUpload(str(VIDEO_PATH), chunksize=10*1024*1024, resumable=True)
    request = youtube.videos().insert(part=','.join(body.keys()), body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"    Uploaded {int(status.progress() * 100)}%...", flush=True)

    video_id = response['id']
    url = f"https://youtu.be/{video_id}"
    print(f"\n[+] SUCCESS! Published to YouTube: {url}")

    # Set Custom Thumbnail
    if THUMBNAIL_PATH.exists():
        try:
            print(f"[*] Setting custom thumbnail from {THUMBNAIL_PATH}...")
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(str(THUMBNAIL_PATH))
            ).execute()
            print("[+] Custom thumbnail uploaded and set successfully!")
        except Exception as e:
            print(f"[!] Thumbnail notice: {e}")

    # Add to Playlist if available
    playlist_id = "PLfzRdkqjvvw0"
    try:
        print(f"[*] Adding video to channel playlist {playlist_id}...")
        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {
                        "kind": "youtube#video",
                        "videoId": video_id
                    }
                }
            }
        ).execute()
        print("[+] Added to playlist successfully!")
    except Exception as pe:
        print(f"[!] Playlist notice: {pe}")

    # Dispatch Telegram Alert
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "blobby_pipeline"))
        from telegram_notify import send_blobby_notification
        send_blobby_notification(
            f"🎬 <b>Episode 6 ('The Grand Speedway Race') Published to YouTube!</b>\n\n"
            f"📌 <b>Title:</b> {title}\n"
            f"🔗 <b>Watch Video:</b> {url}\n"
            f"🏆 <b>Soundtrack:</b> Disney-Quality Master with Sung Dialogues\n\n"
            f"✨ <i>Blobby World Pipeline</i>"
        )
        print("[+] Telegram alert sent to @blobby_world_bot!")
    except Exception as te:
        print(f"[!] Telegram alert notice: {te}")

    # Automatic Shorts Promotional Triad Launch (1M+ Formula)
    try:
        print("\n[*] Automatically launching Episode 6 Shorts Promotional Triad...", flush=True)
        import subprocess
        shorts_script = PROJECT_ROOT / "pipeline" / "build_and_upload_ep006_shorts.py"
        if shorts_script.exists():
            subprocess.run(["python", "-u", str(shorts_script)])
            print("[+] Episode 6 Shorts Triad automatically built and published!")
    except Exception as se:
        print(f"[!] Shorts launch notice: {se}")

    return url

if __name__ == "__main__":
    upload()
