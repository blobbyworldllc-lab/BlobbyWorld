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

def publish(job_id: str):
    manifest_path = SCRIPT_DIR / "workspace" / f"job_{job_id}.json"
    if not manifest_path.exists():
        print(f"Error: Job manifest '{manifest_path}' not found.")
        sys.exit(1)

    with open(manifest_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    token_path = SCRIPT_DIR / "token.json"
    if not token_path.exists():
        token_path = Path("token.json")

    if not token_path.exists():
        print(f"Error: YouTube OAuth credentials 'token.json' not found at {token_path}.")
        print("Please authenticate with Google OAuth to generate 'token.json' with scope: https://www.googleapis.com/auth/youtube.upload")
        sys.exit(1)

    creds = Credentials.from_authorized_user_file(str(token_path), ['https://www.googleapis.com/auth/youtube.upload'])
    youtube = build('youtube', 'v3', credentials=creds)

    body = {
        'snippet': {
            'title': meta['title'],
            'description': meta['description'],
            'tags': meta.get('tags', ['Kids Song', 'Blobby World', 'Educational', 'Cartoon for Kids', 'Toddler Videos', 'Shorts']),
            'categoryId': '27' # Education
        },
        'status': {
            'privacyStatus': 'public',
            'selfDeclaredMadeForKids': True  # Essential for kids audience
        }
    }

    media = MediaFileUpload(meta['file_path'], chunksize=-1, resumable=True)
    request = youtube.videos().insert(part=','.join(body.keys()), body=body, media_body=media)
    response = request.execute()
    print(f"Successfully published: https://youtu.be/{response['id']}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python upload_youtube.py <job_id>")
        sys.exit(1)
    publish(sys.argv[1])
