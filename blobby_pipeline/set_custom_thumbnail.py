import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

TOKEN_FILE = Path(__file__).resolve().parent / "token.json"
creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
youtube = build("youtube", "v3", credentials=creds)

video_id = "ASQfyHN_K8U"
thumb_path = Path("pipeline/episodes/ep004/thumbnail_viv_hero.jpg")

print(f"[*] Setting custom thumbnail for {video_id}...")
media = MediaFileUpload(str(thumb_path), mimetype="image/jpeg")
res = youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
print("[✅] Thumbnail updated successfully:", res)
