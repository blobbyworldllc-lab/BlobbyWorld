import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

TOKEN_FILE = Path(__file__).resolve().parent / "token.json"
creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
youtube = build("youtube", "v3", credentials=creds)

# 1. Check or create playlist "Blobby World Songs & Freeze Dances for Kids"
pl_title = "Blobby World Songs & Freeze Dances for Kids"
pl_res = youtube.playlists().list(part="snippet", mine=True, maxResults=25).execute()

target_pl_id = None
for item in pl_res.get("items", []):
    if item["snippet"]["title"] == pl_title:
        target_pl_id = item["id"]
        print(f"[*] Found existing playlist: {target_pl_id}")
        break

if not target_pl_id:
    print(f"[*] Creating playlist: '{pl_title}'...")
    new_pl = youtube.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": pl_title,
                "description": "Fun, educational songs and freeze dances for toddlers and kids with Viv, Mom, and Zoombot! Sing, dance, and learn teamwork!",
                "defaultLanguage": "en"
            },
            "status": {
                "privacyStatus": "private"  # owner's rule: uploads private, see pipeline/upload_policy.py
            }
        }
    ).execute()
    target_pl_id = new_pl["id"]
    print(f"[✅] Created playlist ID: {target_pl_id}")

# 2. Add Episode 4 to playlist
ep4_id = "ASQfyHN_K8U"
try:
    item_res = youtube.playlistItems().insert(
        part="snippet",
        body={
            "snippet": {
                "playlistId": target_pl_id,
                "resourceId": {
                    "kind": "youtube#video",
                    "videoId": ep4_id
                }
            }
        }
    ).execute()
    print(f"[✅] Successfully added Episode 4 ({ep4_id}) to playlist!")
except Exception as e:
    print(f"[!] Playlist insert notice: {e}")
