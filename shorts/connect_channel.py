"""Connect one YouTube channel to the Shorts uploader. Run it on your own computer.

From your BlobbyWorld folder (where blobby_pipeline/client_secrets.json lives):
    git fetch origin shorts-hunt; git show origin/shorts-hunt:shorts/connect_channel.py | python - "Gus Asks Why"

It opens Google's sign-in page in your browser. You sign in, pick the channel and
press Allow. Google hands the answer back to this script on your own computer
(localhost). The script checks the approved channel is the one you named, then
stores the sign-in straight into the repo's GitHub Actions secret
YT_TOKEN_<CHANNEL> with `gh secret set`. Nothing secret is printed or written to disk.
"""
import json, subprocess, sys
from pathlib import Path

REPO = "blobbyworldllc-lab/BlobbyWorld"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]


def need(mod, pkg):
    try:
        __import__(mod)
    except ImportError:
        print(f"Installing {pkg} ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", pkg])


def secret_name(channel):
    return "YT_TOKEN_" + "".join(ch if ch.isalnum() else "_" for ch in channel.upper())


def main():
    if len(sys.argv) < 2:
        sys.exit('usage: ... | python - "Channel Name"')
    channel = sys.argv[1]
    secrets_file = Path("blobby_pipeline") / "client_secrets.json"
    if not secrets_file.exists():
        sys.exit(f"Run this from your BlobbyWorld folder: {secrets_file} not found here.")
    try:
        subprocess.run(["gh", "auth", "status"], check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("GitHub CLI isn't signed in. Run: gh auth login   then run this again.")
    need("google_auth_oauthlib", "google-auth-oauthlib")
    need("googleapiclient", "google-api-python-client")
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    print(f'Your browser will open. Sign in, pick the "{channel}" channel, then press Allow.')
    flow = InstalledAppFlow.from_client_secrets_file(str(secrets_file), scopes=SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent select_account", access_type="offline",
                                  success_message="Done. You can close this tab.")
    if not creds.refresh_token:
        sys.exit("Google didn't return a lasting sign-in. Run this again.")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    names = [c["snippet"]["title"] for c in yt.channels().list(part="snippet", mine=True).execute().get("items", [])]
    norm = lambda s: s.lower().replace(" ", "")
    if not any(norm(n) == norm(channel) for n in names):
        sys.exit(f'You approved {names}, not "{channel}". Nothing was saved. Run it again and pick "{channel}".')
    name = secret_name(channel)
    r = subprocess.run(["gh", "secret", "set", name, "-R", REPO], input=creds.to_json(), text=True,
                       capture_output=True)
    if r.returncode != 0:
        sys.exit("GitHub refused to save the secret: " + (r.stderr or r.stdout).strip())
    print(f'Connected "{channel}". Saved as the repo secret {name}. You can close this window.')


if __name__ == "__main__":
    main()
