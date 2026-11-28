import os
import sys
import json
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

SHORTS_MANIFEST = [
    {
        "file": "short_ep3_tornado.mp4",
        "title": "Toy Tornado Clean-Up! 🌪️ Zoom Around the Room #Shorts",
        "description": "Can Viv and Zoombot clean up the giant toy tornado before Mom comes back? Watch the full Episode 3: https://youtu.be/U3MRXiURp74\n\n#BlobbyWorld #KidsSongs #Cartoon #3DAnimation #Shorts #ToddlerFun",
        "tags": ["BlobbyWorld", "KidsSongs", "Cartoon", "CleanUpSong", "Shorts", "3DAnimation", "ToddlerSongs"]
    },
    {
        "file": "short_ep3_speed_race.mp4",
        "title": "Zoombot Speed Race! 🏎️ Power Up & Clean Fast #Shorts",
        "description": "Zoombot activates super turbo cleaning wheels! Watch the full Episode 3 song: https://youtu.be/U3MRXiURp74\n\n#BlobbyWorld #KidsSongs #Cartoon #RobotDance #Shorts #3DAnimation",
        "tags": ["BlobbyWorld", "KidsSongs", "RobotSong", "Shorts", "3DAnimation", "AnimationForKids"]
    },
    {
        "file": "short_ep3_freeze_dance.mp4",
        "title": "Freeze Dance Challenge! 🧊 Stop & Freeze! #Shorts",
        "description": "Ready to dance and freeze? Follow along with Viv, Mom and Zoombot! Full song: https://youtu.be/U3MRXiURp74\n\n#BlobbyWorld #FreezeDance #ActionSongs #Shorts #ToddlerDance #KidsSongs",
        "tags": ["BlobbyWorld", "FreezeDance", "ActionSongs", "Shorts", "ToddlerDance", "PreschoolMusic"]
    },
    {
        "file": "short_bugs_kindness.mp4",
        "title": "Be Kind to Bugs! 🐝 Herpet's Lesson #Shorts",
        "description": "Never hurt gentle insects! Sing along with Herpet and the Blobby World gang. Watch full episode: https://youtu.be/7bB7O49AiN4\n\n#BlobbyWorld #KindnessSongs #Shorts #ToddlerSongs #SaveTheBees",
        "tags": ["BlobbyWorld", "KindnessSongs", "Herpet", "Shorts", "KidsSongs", "ToddlerKindness"]
    },
    {
        "file": "short_camp_adventure.mp4",
        "title": "Summer Camp Fun! ⛺ Grab Your Hat & Let's Play #Shorts",
        "description": "Sunscreen on, hat on tight, ready for summer camp adventures! Watch the full video: https://youtu.be/iuw4h9Ja0xQ\n\n#BlobbyWorld #CampSongs #Shorts #SummerFun #KidsMusicVideo",
        "tags": ["BlobbyWorld", "CampSongs", "SummerSongs", "Shorts", "KidsMusic", "OutdoorKids"]
    }
]

def upload_all_shorts():
    if not TOKEN_FILE.exists():
        print("[!] token.json not found!")
        return

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    youtube = build("youtube", "v3", credentials=creds)

    for item in SHORTS_MANIFEST:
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
                "categoryId": "1"  # Film & Animation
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
        time.sleep(3)

if __name__ == "__main__":
    upload_all_shorts()
