import os
import sys
import json
import urllib.parse
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
CLIENT_SECRETS = PROJECT_ROOT / "blobby_pipeline" / "client_secrets.json"
TOKEN_FILE = PROJECT_ROOT / "blobby_pipeline" / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]

def exchange_url_or_code(raw_input: str):
    # If the user pasted the full URL: http://localhost:8095/?state=...&code=4/0A...
    if "code=" in raw_input:
        parsed = urllib.parse.urlparse(raw_input)
        params = urllib.parse.parse_qs(parsed.query)
        code = params.get("code", [raw_input])[0]
        state = params.get("state", [None])[0]
    else:
        code = raw_input.strip()
        state = None

    print(f"Extracted code: {code[:15]}... (state: {state})")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_SECRETS),
        scopes=SCOPES,
        redirect_uri="http://localhost:8095/"
    )

    flow.fetch_token(code=code)
    creds = flow.credentials

    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(creds.to_json())

    print(f"[+] SUCCESS! New token written to {TOKEN_FILE}")
    print("[+] Launching upload now...")

    import subprocess
    subprocess.run(["python", "-u", str(PROJECT_ROOT / "pipeline" / "upload_ep006_master.py")])

if __name__ == "__main__":
    if len(sys.argv) > 1:
        exchange_url_or_code(sys.argv[1])
    else:
        print("Usage: python exchange_code.py <pasted_url_or_code>")
