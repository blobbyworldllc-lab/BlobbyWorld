"""One-time YouTube upload access for a named channel (Google consent link).

Step "start": prints a Google consent link (PKCE). Step "finish": takes the address
Google sends the browser back to after the owner approves on Google's own page,
checks that the approved channel is the one requested, and saves the token
encrypted (key derived from the OAuth client secret held in repo secrets), so no
secret ever appears in a log or in plain text in the repo.
"""
import base64, hashlib, json, os, sys, time
from pathlib import Path
import urllib.request, urllib.parse, urllib.error

SCOPES = "https://www.googleapis.com/auth/youtube"  # covers videos.insert; allowed for device sign-in


def client():
    raw = json.loads(os.environ["YT_CLIENT_SECRET_JSON"])
    kind = next(iter(raw))
    c = raw[kind]
    return kind, c["client_id"], c["client_secret"]


def fernet():
    from cryptography.fernet import Fernet
    _, _, secret = client()
    key = base64.urlsafe_b64encode(hashlib.sha256(("shorts-token:" + secret).encode()).digest())
    return Fernet(key)


def post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}")


def lookup_handle(handle):
    tok = os.environ.get("YT_TOKEN_JSON")
    if not tok:
        print("no existing token for lookup"); return
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_info(json.loads(tok))
    if not creds.valid:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    items = yt.channels().list(part="snippet,statistics", forHandle=handle).execute().get("items", [])
    if not items:
        print(f"LOOKUP {handle}: not found"); return
    for it in items:
        s = it["snippet"]
        print(f"LOOKUP {handle}: id={it['id']} title={s['title']!r} published={s.get('publishedAt')} "
              f"videos={it.get('statistics', {}).get('videoCount')}")


REDIRECT = "http://localhost:8095/"
AUTH_SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
               "https://www.googleapis.com/auth/youtube",
               "https://www.googleapis.com/auth/yt-analytics.readonly"]


def start(handle, out):
    """Make the Google consent link (PKCE + state). Only the link is printed; the
    verifier and state are saved encrypted for the finish step."""
    import secrets as pysecrets
    kind, cid, _ = client()
    print(f"CLIENT_KIND {kind}")
    lookup_handle(handle)
    verifier = pysecrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = pysecrets.token_urlsafe(16)
    q = {"client_id": cid, "redirect_uri": REDIRECT, "response_type": "code", "scope": " ".join(AUTH_SCOPES),
         "access_type": "offline", "prompt": "consent select_account", "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256"}
    print("AUTH_URL https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(fernet().encrypt(json.dumps({"verifier": verifier, "state": state}).encode()))
    return 0


def finish(want_title, state_path, callback, token_out):
    _, cid, secret = client()
    st = json.loads(fernet().decrypt(Path(state_path).read_bytes()))
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(callback).query)
    if qs.get("state", [""])[0] != st["state"]:
        print("REFUSED: state does not match"); return 8
    if "code" not in qs:
        print(f"TOKEN_ERROR {qs.get('error', ['no_code'])[0]}"); return 4
    tok = post("https://oauth2.googleapis.com/token", {
        "client_id": cid, "client_secret": secret, "code": qs["code"][0], "code_verifier": st["verifier"],
        "redirect_uri": REDIRECT, "grant_type": "authorization_code"})
    if "refresh_token" not in tok:
        print(f"TOKEN_ERROR {tok.get('error', 'no_refresh_token')}"); return 6
    info = {"token": tok["access_token"], "refresh_token": tok["refresh_token"],
            "token_uri": "https://oauth2.googleapis.com/token", "client_id": cid,
            "client_secret": secret, "scopes": AUTH_SCOPES}
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=Credentials.from_authorized_user_info(info), cache_discovery=False)
    names = [c["snippet"]["title"] for c in yt.channels().list(part="snippet", mine=True).execute().get("items", [])]
    print(f"APPROVED_CHANNELS {names}")
    norm = lambda s: s.lower().replace(" ", "")
    if not any(norm(want_title) == norm(n) for n in names):
        print("REFUSED: approved channel is not the requested one; nothing saved"); return 7
    Path(token_out).parent.mkdir(parents=True, exist_ok=True)
    Path(token_out).write_bytes(fernet().encrypt(json.dumps(info).encode()))
    print(f"SAVED {token_out}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "start":
        sys.exit(start(sys.argv[2], sys.argv[3]))
    if cmd == "finish":
        sys.exit(finish(sys.argv[2], sys.argv[3], os.environ["CALLBACK"], sys.argv[4]))
    sys.exit(f"unknown {cmd}")
