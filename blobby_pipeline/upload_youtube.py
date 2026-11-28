import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

SCRIPT_DIR = Path(__file__).resolve().parent
env_path = SCRIPT_DIR / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)

def publish_episode(video_file: str, package_file: str = None):
    token_path = SCRIPT_DIR / "token.json"
    if not token_path.exists():
        token_path = Path("token.json")

    if not token_path.exists():
        print(f"Error: YouTube OAuth credentials 'token.json' not found at {token_path}.")
        print("Please authenticate with Google OAuth to generate 'token.json': python blobby_pipeline/auth_youtube.py")
        sys.exit(1)

    creds = Credentials.from_authorized_user_file(str(token_path), [
        'https://www.googleapis.com/auth/youtube.upload',
        'https://www.googleapis.com/auth/youtube'
    ])
    youtube = build('youtube', 'v3', credentials=creds)

    title = "Zoom Around the Room! 🤖 Clean-Up Song for Kids + Freeze Dance | Blobby World"
    description = "Clean-up song for kids with Zoom-Bot! #BlobbyWorld #KidsSongs #EducationalVideos"
    tags = ["mom", "herpet", "zoom-bot", "blobbies", "blobby world", "kids songs", "clean up song"]

    if package_file and Path(package_file).exists():
        with open(package_file, "r", encoding="utf-8-sig") as f:
            pkg = json.load(f)
            title = pkg.get("title", title)
            description = pkg.get("description", description)
            tags = pkg.get("tags", tags)

    body = {
        'snippet': {
            'title': title,
            'description': description,
            'tags': tags,
            'categoryId': '27' # Education
        },
        'status': {
            'privacyStatus': 'private',  # owner's rule: uploads private, see pipeline/upload_policy.py
            'selfDeclaredMadeForKids': True
        }
    }

    print(f"[*] Uploading '{video_file}' to YouTube...")
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part=','.join(body.keys()), body=body, media_body=media)
    response = request.execute()
    url = f"https://youtu.be/{response['id']}"
    print(f"[*] Successfully published: {url}")

    # Set custom thumbnail if available
    thumb_path = None
    if package_file and Path(package_file).exists():
        p_dir = Path(package_file).parent
        for cand in [p_dir / "thumbnail_ep005.jpg", p_dir / "thumbnail.jpg", p_dir / "thumbnail.png"]:
            if cand.exists():
                thumb_path = cand
                break
    if thumb_path and thumb_path.exists():
        try:
            print(f"[*] Setting custom thumbnail from {thumb_path}...")
            youtube.thumbnails().set(videoId=response['id'], media_body=MediaFileUpload(str(thumb_path))).execute()
            print("[*] Custom thumbnail set successfully!")
        except Exception as te:
            print(f"[!] Thumbnail upload notice: {te}")

    try:
        from telegram_notify import send_blobby_notification
        send_blobby_notification(
            f"🎬 <b>New Episode Published to YouTube!</b>\n\n"
            f"📌 <b>Title:</b> {title}\n"
            f"🔗 <b>Watch:</b> {url}\n\n"
            f"✨ <i>Blobby World Pipeline</i>"
        )
    except Exception as e:
        print(f"[!] Notification dispatch notice: {e}")

    return url

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Upload Blobby World video to YouTube")
    parser.add_argument("video_pos", nargs="?", help="Positional video file path")
    parser.add_argument("pkg_pos", nargs="?", help="Positional upload package path")
    parser.add_argument("--video", "-v", help="Video file path")
    parser.add_argument("--package", "-p", help="Upload package JSON path")
    args = parser.parse_args()

    v_path = args.video or args.video_pos or "pipeline/episodes/ep003/BlobbyWorld_Episode3_v1.mp4"
    p_path = args.package or args.pkg_pos or "pipeline/episodes/ep003/upload_package.json"

    publish_episode(v_path, p_path)

