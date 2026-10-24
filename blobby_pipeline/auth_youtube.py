import os
import sys
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/yt-analytics.readonly",  # pipeline/analytics.py
]

SCRIPT_DIR = Path(__file__).resolve().parent
CLIENT_SECRETS_FILE = SCRIPT_DIR / "client_secrets.json"
TOKEN_FILE = SCRIPT_DIR / "token.json"

def authenticate():
    if not CLIENT_SECRETS_FILE.exists():
        print(f"Error: {CLIENT_SECRETS_FILE} not found.")
        sys.exit(1)
        
    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_SECRETS_FILE),
        scopes=SCOPES
    )
    
    print("Launching local server and browser for YouTube authorization...", flush=True)
    creds = flow.run_local_server(port=8095, prompt="consent", success_message="YouTube authorization successful! You can close this tab and return to the terminal.")
    
    with open(TOKEN_FILE, "w", encoding="utf-8") as token:
        token.write(creds.to_json())
        
    print(f"Successfully generated YouTube upload token at: {TOKEN_FILE}", flush=True)

if __name__ == "__main__":
    authenticate()
