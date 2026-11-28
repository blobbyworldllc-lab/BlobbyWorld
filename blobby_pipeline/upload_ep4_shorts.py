"""
Upload Episode 4 Promotional Shorts to YouTube.
"""

import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

SCRIPT_DIR = Path(__file__).resolve().parent
TOKEN_FILE = SCRIPT_DIR / "token.json"
SHORTS_DIR = SCRIPT_DIR.parent / "pipeline" / "shorts"

EP4_SHORTS_MANIFEST = [
    {
        "file": "short_ep4_steer_rescue.mp4",
        "title": "Steer Left, Steer Right! 🚒 Fire Truck Rescue Song #Shorts",
        "description": "Drive the red fire truck with Viv and Zoombot! Can you steer the wheel left and right? 🚒✨\n\nWatch full Episode 4: https://youtu.be/ASQfyHN_K8U\n\n#BlobbyWorld #RescueTeam #FireTruckSong #KidsSongs #3DAnimation #Shorts #ToddlerFun",
        "tags": ["BlobbyWorld", "RescueTeam", "FireTruckSong", "KidsSongs", "Shorts", "3DAnimation", "ToddlerSongs"]
    },
    {
        "file": "short_ep4_freeze_challenge.mp4",
        "title": "Freeze Dance Challenge! 🧊 3... 2... 1... Stop & Freeze! #Shorts",
        "description": "Can you freeze like a statue with Viv, Mom, and Zoombot? Don't wiggle! 🧊🎉\n\nWatch full Episode 4: https://youtu.be/ASQfyHN_K8U\n\n#BlobbyWorld #FreezeDance #ActionSongs #Shorts #ToddlerDance #KidsSongs #StopAndFreeze",
        "tags": ["BlobbyWorld", "FreezeDance", "ActionSongs", "Shorts", "ToddlerDance", "PreschoolMusic", "StopAndFreeze"]
    },
    {
        "file": "short_ep4_zoombot_drone.mp4",
        "title": "Zoombot Drone Power! 🚁 Rescue Team Scanner #Shorts",
        "description": "Zoombot activates flying drone rotors and scans for friends in need! 🚁💙\n\nWatch full Episode 4: https://youtu.be/ASQfyHN_K8U\n\n#BlobbyWorld #KidsSongs #Cartoon #RobotDance #Shorts #3DAnimation #Zoombot",
        "tags": ["BlobbyWorld", "KidsSongs", "RobotSong", "Shorts", "3DAnimation", "AnimationForKids", "Zoombot"]
    }
]

def upload_ep4_shorts():
    if not TOKEN_FILE.exists():
        print("[!] token.json not found!")
        return

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    youtube = build("youtube", "v3", credentials=creds)

    uploaded_urls = []
    for item in EP4_SHORTS_MANIFEST:
        video_path = SHORTS_DIR / item["file"]
        if not video_path.exists():
            print(f"[!] File not found: {video_path}")
            continue

        print(f"[*] Uploading Short: {item['title']}...")
        body = {
            "snippet": {
                "title": item["title"],
                "description": item["description"],
                "tags": item["tags"],
                "categoryId": "27"  # Education
            },
            "status": {
                "privacyStatus": "private",  # owner's rule: uploads private, see pipeline/upload_policy.py
                "selfDeclaredMadeForKids": True
            }
        }
        media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
        request = youtube.videos().insert(part=",".join(body.keys()), body=body, media_body=media)
        res = request.execute()
        video_id = res["id"]
        short_url = f"https://youtube.com/shorts/{video_id}"
        print(f"✅ Published Short: {short_url}")
        uploaded_urls.append((item['title'], short_url))
        time.sleep(3)

    print("\n=== ALL EPISODE 4 SHORTS PUBLISHED ===")
    lines = ["📱 <b>New Episode 4 Promotional Shorts Published!</b>\n"]
    for title, url in uploaded_urls:
        print(f"- {title}: {url}")
        lines.append(f"• <a href='{url}'>{title}</a>")
    lines.append("\n🎬 <i>Full Episode 4:</i> https://youtu.be/ASQfyHN_K8U")

    try:
        from telegram_notify import send_blobby_notification
        send_blobby_notification("\n".join(lines))
    except Exception as e:
        print(f"[!] Notification dispatch notice: {e}")

if __name__ == "__main__":
    upload_ep4_shorts()
