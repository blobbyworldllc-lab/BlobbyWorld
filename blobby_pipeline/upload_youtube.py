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
            'privacyStatus': 'public',
            'selfDeclaredMadeForKids': True
        }
    }

    print(f"[*] Uploading '{video_file}' to YouTube...")
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part=','.join(body.keys()), body=body, media_body=media)
    response = request.execute()
    url = f"https://youtu.be/{response['id']}"
    print(f"[*] Successfully published: {url}")
    return url

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].endswith(".mp4"):
        pkg = sys.argv[2] if len(sys.argv) > 2 else None
        publish_episode(sys.argv[1], pkg)
    elif len(sys.argv) > 1:
        publish(sys.argv[1])
    else:
        ep_video = "pipeline/episodes/ep003/BlobbyWorld_Episode3_v1.mp4"
        ep_pkg = "pipeline/episodes/ep003/upload_package.json"
        publish_episode(ep_video, ep_pkg)

