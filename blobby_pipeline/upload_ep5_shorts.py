"""
Upload Episode 5 Promotional Shorts to YouTube (1M+ View Engine).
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
EP5_URL = "https://youtu.be/q5CPPyLpKfU"

EP5_SHORTS_MANIFEST = [
    {
        "file": "short_ep5_race_launch.mp4",
        "title": "Ready Set Go! 🏎️💨 Robot Race Launch & Backflip #Shorts",
        "description": f"Overhead lights turn green! Watch Bot 54 and Bot 45 launch into the race with a backflip over a monster truck! 🏎️💨✨\n\nWatch full Episode 5: {EP5_URL}\n\n#BlobbyWorld #RaceCarSong #ActionSongs #KidsSongs #3DAnimation #Shorts #ToddlerFun",
        "tags": ["BlobbyWorld", "RaceCarSong", "ActionSongs", "KidsSongs", "Shorts", "3DAnimation", "ToddlerSongs", "ReadySetGo"]
    },
    {
        "file": "short_ep5_trophy_crash.mp4",
        "title": "Oops, We Won! 🏆 Giant Gold Trophy Dome Crash! #Shorts",
        "description": f"Wait, where's the finish? CRASH into the giant gold cup! We picked it right up! 🏆🎉\n\nWatch full Episode 5: {EP5_URL}\n\n#BlobbyWorld #OopsWeWon #KidsSongs #Shorts #ToddlerHumor #CartoonsForKids #FunnyMoments",
        "tags": ["BlobbyWorld", "OopsWeWon", "KidsSongs", "Shorts", "ToddlerHumor", "TrophyCrash", "PreschoolMusic"]
    },
    {
        "file": "short_ep5_rocket_flight.mp4",
        "title": "Can Race Cars Fly? 🚀 Pop-Out Rocket Wings! #Shorts",
        "description": f"Who says race cars can't fly? Pop-out wings and rocket thrusters soar into the sunset! 🚀☁️✨\n\nWatch full Episode 5: {EP5_URL}\n\n#BlobbyWorld #FlyingCar #KidsSongs #Shorts #3DAnimation #Cartoon #SunsetFlight",
        "tags": ["BlobbyWorld", "FlyingCar", "KidsSongs", "Shorts", "3DAnimation", "Cartoon", "RocketWings"]
    }
]

def upload_ep5_shorts():
    if not TOKEN_FILE.exists():
        print("[!] token.json not found!")
        return

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    youtube = build("youtube", "v3", credentials=creds)

    uploaded_urls = []
    for item in EP5_SHORTS_MANIFEST:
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
        print(f"[OK] Published Short: {short_url}")
        uploaded_urls.append((item['title'], short_url))
        time.sleep(3)

    print("\n=== ALL EPISODE 5 SHORTS PUBLISHED ===")
    lines = ["📱 <b>New Episode 5 Promotional Shorts Published!</b>\n"]
    for title, url in uploaded_urls:
        print(f"- {title}: {url}")
        lines.append(f"• <a href='{url}'>{title}</a>")
    lines.append(f"\n🎬 <i>Full Episode 5:</i> {EP5_URL}")

    try:
        from telegram_notify import send_blobby_notification
        send_blobby_notification("\n".join(lines))
    except Exception as e:
        print(f"[!] Notification dispatch notice: {e}")

if __name__ == "__main__":
    upload_ep5_shorts()
