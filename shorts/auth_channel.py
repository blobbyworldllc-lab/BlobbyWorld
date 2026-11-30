"""One-time YouTube upload access for a named channel (Google device sign-in).

Step "start": asks Google for a device code and prints only the short code and the
page to open. Step "finish": waits for the owner to approve on Google's own page,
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


def start(handle, out):
    kind, cid, _ = client()
    print(f"CLIENT_KIND {kind}")
    lookup_handle(handle)
    r = post("https://oauth2.googleapis.com/device/code", {"client_id": cid, "scope": SCOPES})
    if "user_code" not in r:
        print(f"DEVICE_ERROR {r.get('error')} {r.get('error_description', '')}")
        return 3
    print(f"OPEN {r.get('verification_url')}")
    print(f"CODE {r['user_code']}")
    print(f"EXPIRES_IN {r.get('expires_in')}")
    Path(out).write_bytes(fernet().encrypt(json.dumps(r).encode()))
    return 0


def finish(want_title, state, token_out):
    _, cid, secret = client()
    d = json.loads(fernet().decrypt(Path(state).read_bytes()))
    interval = int(d.get("interval", 5))
    deadline = time.time() + min(int(d.get("expires_in", 1800)), 1750)
    tok = None
    while time.time() < deadline:
        time.sleep(interval)
        r = post("https://oauth2.googleapis.com/token", {
            "client_id": cid, "client_secret": secret, "device_code": d["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if "access_token" in r:
            tok = r; break
        err = r.get("error")
        if err == "slow_down":
            interval += 5
        elif err != "authorization_pending":
            print(f"TOKEN_ERROR {err}"); return 4
    if not tok:
        print("TOKEN_ERROR expired_without_approval"); return 5
    if "refresh_token" not in tok:
        print("TOKEN_ERROR no_refresh_token"); return 6
    info = {"token": tok["access_token"], "refresh_token": tok["refresh_token"],
            "token_uri": "https://oauth2.googleapis.com/token", "client_id": cid,
            "client_secret": secret, "scopes": [SCOPES]}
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
        sys.exit(finish(sys.argv[2], sys.argv[3], sys.argv[4]))
    sys.exit(f"unknown {cmd}")
