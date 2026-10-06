import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

TOKEN_FILE = Path(__file__).resolve().parent / "token.json"
creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
youtube = build("youtube", "v3", credentials=creds)

# 1. Channel Details
ch_res = youtube.channels().list(part="snippet,statistics,status", mine=True).execute()
item = ch_res["items"][0]
print("=== CHANNEL STATUS ===")
print("Title:", item["snippet"]["title"])
print("Custom URL:", item["snippet"].get("customUrl"))
print("Subscribers:", item["statistics"].get("subscriberCount"))
print("Total Views:", item["statistics"].get("viewCount"))
print("Video Count:", item["statistics"].get("videoCount"))

# 2. Recent Videos audit
print("\n=== RECENT VIDEOS & SHORTS AUDIT ===")
v_res = youtube.search().list(part="snippet", forMine=True, maxResults=15, type="video", order="date").execute()
video_ids = [v["id"]["videoId"] for v in v_res.get("items", [])]

if video_ids:
    stats_res = youtube.videos().list(part="snippet,status,statistics,contentDetails", id=",".join(video_ids)).execute()
    for v in stats_res["items"]:
        snip = v["snippet"]
        stat = v["statistics"]
        status = v["status"]
        print(f"\nID: {v['id']}")
        print(f"Title: {snip['title']}")
        print(f"Published At: {snip['publishedAt']}")
        print(f"Privacy: {status.get('privacyStatus')}")
        print(f"Made For Kids: {status.get('madeForKids')}, Self Declared: {status.get('selfDeclaredMadeForKids')}")
        print(f"Views: {stat.get('viewCount', 0)}, Likes: {stat.get('likeCount', 0)}, Comments: {stat.get('commentCount', 0)}")
        print(f"Tags Count: {len(snip.get('tags', []))}")
        print(f"Category ID: {snip.get('categoryId')}")
