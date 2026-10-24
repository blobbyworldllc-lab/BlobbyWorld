"""
Approval and YouTube publishing for a packaged episode.

  request   Send the Telegram preview (thumbnail, title, a Short, the
            episode if small enough) with Publish / Discard buttons.
  wait      Wait for your tap (or use `approve` on the laptop). Only taps
            from the configured TELEGRAM_CHAT_ID count.
  approve   Approve from the command line instead of Telegram.
  publish   Upload, only if approved: the episode (Made for Kids, altered/
            synthetic content declared, chapters in the description), its
            thumbnail, add to the playlist, then the Shorts (linking back to
            the episode, optionally released one per day), then a Telegram
            message with the links.

Every finished step is saved in episodes/<ep>/publish.json, so a re-run
continues where it stopped and never uploads anything twice.

Usage:
  python pipeline/publish_episode.py request --episode ep007
  python pipeline/publish_episode.py wait    --episode ep007   # publishes on approval
  python pipeline/publish_episode.py approve --episode ep007 --by vijay
  python pipeline/publish_episode.py publish --episode ep007
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from paths import BLOBBY_PIPELINE, EPISODES  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
DEFAULTS = {
    "privacy": "public",
    "category_id": "27",
    "playlist": "Blobby World Adventures for Kids",
    "shorts_stagger_hours": 24,
    "telegram_video_limit_mb": 49,
}
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube"]


class PublishBlocked(Exception):
    pass


def settings() -> dict:
    return {**DEFAULTS, **(CONFIG.get("publish") or {})}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _paths(episode: str, episodes_dir: Path | None = None) -> dict:
    ep = Path(episodes_dir or EPISODES) / episode
    return {"ep": ep, "pkg_dir": ep / "package", "pkg": ep / "package" / "package.json",
            "approval": ep / "approval.json", "publish": ep / "publish.json"}


def load_package(p: dict) -> dict:
    pkg = _read(p["pkg"])
    if not pkg:
        raise PublishBlocked("no package; run package_episode.py first")
    if pkg.get("verdict") != "pass":
        raise PublishBlocked("the package failed its checks: " + "; ".join(pkg.get("problems", [])))
    return pkg


# --------------------------------------------------------------------------
# Telegram approval
# --------------------------------------------------------------------------

class Telegram:
    """Minimal Telegram Bot API client (same .env as telegram_notify.py)."""

    def __init__(self, token: str | None = None, chat_id: str | None = None, http=None):
        if token is None:
            sys.path.append(str(BLOBBY_PIPELINE))
            from telegram_notify import BLOBBY_CHAT_ID, BLOBBY_TOKEN
            token, chat_id = BLOBBY_TOKEN, chat_id or BLOBBY_CHAT_ID
        if not token:
            raise PublishBlocked("TELEGRAM_BOT_TOKEN is not set (blobby_pipeline/.env)")
        import requests
        self.http = http or requests
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id = str(chat_id)

    def call(self, method: str, files=None, **params):
        r = self.http.post(f"{self.base}/{method}", data=params if files else None,
                           json=None if files else params, files=files, timeout=300)
        data = r.json()
        if not data.get("ok"):
            raise PublishBlocked(f"Telegram {method} failed: {data.get('description')}")
        return data["result"]


def _buttons(episode: str) -> str:
    return json.dumps({"inline_keyboard": [[
        {"text": "🚀 Publish", "callback_data": f"pub:{episode}"},
        {"text": "🗑️ Discard", "callback_data": f"rej:{episode}"}]]})


def request_approval(episode: str, tg: Telegram | None = None, episodes_dir=None) -> dict:
    p = _paths(episode, episodes_dir)
    pkg = load_package(p)
    done = _read(p["publish"], {})
    if done.get("video_id"):
        raise PublishBlocked(f"{episode} is already published: https://youtu.be/{done['video_id']}")
    tg = tg or Telegram()
    s = settings()
    review = _read(p["ep"] / "story_ai_review.json", {})
    scores = review.get("scores") or {}
    score_line = ", ".join(f"{k} {v}" for k, v in scores.items()) or "n/a"
    shorts = "\n".join(f"• {sh['title']} ({sh['seconds']:.0f}s)" for sh in pkg["shorts"])
    caption = (f"🎬 <b>{pkg['title']}</b>\n\nStory scores: {score_line}\n"
               f"Shorts:\n{shorts}\n\nWatch, then tap Publish or Discard.")[:1024]
    with open(p["pkg_dir"] / pkg["thumbnail"], "rb") as f:
        tg.call("sendPhoto", files={"photo": f}, chat_id=tg.chat_id, caption=caption,
                parse_mode="HTML")
    limit = s["telegram_video_limit_mb"] * 1024 * 1024
    previews = [Path(pkg["video"])] + [p["pkg_dir"] / sh["file"] for sh in pkg["shorts"][:1]]
    for v in previews:
        if v.exists() and v.stat().st_size < limit:
            with open(v, "rb") as f:
                tg.call("sendVideo", files={"video": f}, chat_id=tg.chat_id,
                        caption=v.name, supports_streaming="true")
    msg = tg.call("sendMessage", chat_id=tg.chat_id, reply_markup=_buttons(episode),
                  text=f"Publish <b>{pkg['title']}</b> and its {len(pkg['shorts'])} Shorts?",
                  parse_mode="HTML")
    approval = {"status": "pending", "requested_at": _now(), "message_id": msg["message_id"]}
    _write(p["approval"], approval)
    return approval


def record_decision(episode: str, approved: bool, by: str, episodes_dir=None) -> dict:
    p = _paths(episode, episodes_dir)
    approval = _read(p["approval"], {})
    approval.update(status="approved" if approved else "rejected", decided_at=_now(), by=by)
    _write(p["approval"], approval)
    return approval


def wait_for_decision(episode: str, tg: Telegram | None = None, timeout_hours: float = 48,
                      poll_seconds: int = 30, sleep=time.sleep, episodes_dir=None) -> str:
    """Poll Telegram for this episode's button tap. Returns approved/rejected.
    (Don't run blobby_pipeline/bot.py at the same time; it would take the taps.)"""
    p = _paths(episode, episodes_dir)
    tg = tg or Telegram()
    deadline = time.monotonic() + timeout_hours * 3600
    offset = None
    while time.monotonic() < deadline:
        current = _read(p["approval"], {}).get("status")
        if current in ("approved", "rejected"):
            return current  # e.g. approved from the laptop meanwhile
        params = {"timeout": poll_seconds, "allowed_updates": ["callback_query"]}
        if offset is not None:
            params["offset"] = offset
        for upd in tg.call("getUpdates", **params):
            offset = upd["update_id"] + 1
            cq = upd.get("callback_query") or {}
            data = cq.get("data", "")
            chat = str(((cq.get("message") or {}).get("chat") or {}).get("id", ""))
            if data not in (f"pub:{episode}", f"rej:{episode}"):
                continue
            if chat != tg.chat_id:
                continue  # only the owner's chat can approve
            approved = data.startswith("pub:")
            tg.call("answerCallbackQuery", callback_query_id=cq["id"],
                    text="Publishing…" if approved else "Discarded")
            who = (cq.get("from") or {}).get("username") or (cq.get("from") or {}).get("id")
            return record_decision(episode, approved, f"telegram:{who}", episodes_dir)["status"]
        sleep(1)
    raise PublishBlocked(f"no decision on {episode} within {timeout_hours} h")


# --------------------------------------------------------------------------
# YouTube
# --------------------------------------------------------------------------

def youtube_client():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token = BLOBBY_PIPELINE / "token.json"
    if not token.exists():
        raise PublishBlocked("YouTube sign-in missing: run python blobby_pipeline/auth_youtube.py "
                             "(signed in as the Blobby World channel)")
    creds = Credentials.from_authorized_user_file(str(token), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def _media(path: Path, mimetype: str | None = None):
    from googleapiclient.http import MediaFileUpload
    return MediaFileUpload(str(path), mimetype=mimetype, chunksize=-1, resumable=True)


def _status(publish_at: datetime | None, s: dict) -> dict:
    st = {"selfDeclaredMadeForKids": True, "containsSyntheticMedia": True,
          "privacyStatus": s["privacy"]}
    if publish_at:
        st.update(privacyStatus="private",
                  publishAt=publish_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"))
    return st


def _upload(yt, path: Path, title: str, description: str, tags: list, status: dict, s: dict,
            media=_media) -> str:
    body = {"snippet": {"title": title, "description": description, "tags": tags,
                        "categoryId": s["category_id"], "defaultLanguage": "en",
                        "defaultAudioLanguage": "en"},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media(path, "video/mp4"))
    response = None
    while response is None:
        _, response = req.next_chunk()
    return response["id"]


def _playlist_id(yt, title: str) -> str:
    page = None
    while True:
        res = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page).execute()
        for item in res.get("items", []):
            if item["snippet"]["title"] == title:
                return item["id"]
        page = res.get("nextPageToken")
        if not page:
            break
    created = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": title, "defaultLanguage": "en",
                    "description": "Every Blobby World adventure, in order."},
        "status": {"privacyStatus": "public"}}).execute()
    return created["id"]


def publish(episode: str, yt=None, tg: Telegram | None = None, media=_media,
            now=None, episodes_dir=None) -> dict:
    p = _paths(episode, episodes_dir)
    pkg = load_package(p)
    approval = _read(p["approval"], {})
    if approval.get("status") != "approved":
        raise PublishBlocked(f"{episode} is not approved (status: {approval.get('status', 'none')}); "
                             "tap Publish in Telegram or run `publish_episode.py approve`")
    s = settings()
    yt = yt or youtube_client()
    done = _read(p["publish"], {"episode": episode, "shorts": {}})
    save = lambda: _write(p["publish"], done)  # noqa: E731

    if not done.get("video_id"):
        done["video_id"] = _upload(yt, Path(pkg["video"]), pkg["title"], pkg["description"],
                                   pkg["tags"], _status(None, s), s, media)
        done["video_uploaded_at"] = _now()
        save()
    url = f"https://youtu.be/{done['video_id']}"

    if not done.get("thumbnail_set"):
        try:
            yt.thumbnails().set(videoId=done["video_id"],
                                media_body=media(p["pkg_dir"] / pkg["thumbnail"], "image/jpeg")).execute()
            done["thumbnail_set"] = True
            done.pop("thumbnail_error", None)
        except Exception as e:  # e.g. channel not verified for custom thumbnails
            done["thumbnail_error"] = str(e)[:300]
        save()

    if not done.get("playlist_item"):
        pl = _playlist_id(yt, s["playlist"])
        item = yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": pl, "resourceId": {"kind": "youtube#video",
                                             "videoId": done["video_id"]}}}).execute()
        done["playlist_item"] = item["id"]
        save()

    start = now or datetime.now(timezone.utc)
    for n, sh in enumerate(pkg["shorts"]):
        if sh["file"] in done["shorts"]:
            continue
        stagger = float(s["shorts_stagger_hours"])
        when = start + timedelta(hours=stagger * (n + 1)) if stagger > 0 else None
        desc = (f"{sh['title'].replace('#Shorts', '').strip()}\n\n"
                f"Watch the full episode: {url}\n\n#Shorts #BlobbyWorld #KidsCartoon")
        vid = _upload(yt, p["pkg_dir"] / sh["file"], sh["title"], desc,
                      pkg["tags"][:10], _status(when, s), s, media)
        done["shorts"][sh["file"]] = {"video_id": vid,
                                      "publish_at": when.isoformat() if when else "now"}
        save()

    if not done.get("notified"):
        try:
            tg = tg or Telegram()
            lines = "\n".join(f"• https://youtube.com/shorts/{v['video_id']} ({v['publish_at'][:16]})"
                              for v in done["shorts"].values())
            warn = f"\n⚠️ Thumbnail not set: {done['thumbnail_error']}" if done.get("thumbnail_error") else ""
            tg.call("sendMessage", chat_id=tg.chat_id, parse_mode="HTML",
                    text=f"✅ <b>Published:</b> {pkg['title']}\n{url}\n\nShorts:\n{lines}{warn}")
            done["notified"] = True
            save()
        except Exception as e:
            print(f"[!] Telegram notice failed: {e}")
    if not done.get("registered"):
        try:  # so the idea finder knows this theme was just used
            import idea_finder
            idea_finder.register_published(episode, pkg["title"], done["video_id"])
            done["registered"] = True
        except Exception as e:
            print(f"[!] episode registry not updated: {e}")
    done["completed_at"] = done.get("completed_at") or _now()
    save()
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["request", "wait", "approve", "reject", "publish"])
    ap.add_argument("--episode", required=True)
    ap.add_argument("--by", default="cli")
    args = ap.parse_args()
    try:
        if args.action == "request":
            request_approval(args.episode)
            print("Preview sent to Telegram. Waiting for your tap: run `wait`.")
        elif args.action == "approve":
            record_decision(args.episode, True, f"cli:{args.by}")
            print("Approved. Run `publish`.")
        elif args.action == "reject":
            record_decision(args.episode, False, f"cli:{args.by}")
            print("Rejected.")
        elif args.action == "wait":
            decision = wait_for_decision(args.episode)
            print(f"Decision: {decision}")
            if decision == "approved":
                done = publish(args.episode)
                print(f"Published: https://youtu.be/{done['video_id']}")
        else:
            done = publish(args.episode)
            print(f"Published: https://youtu.be/{done['video_id']}")
    except PublishBlocked as e:
        print(f"STOPPED: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
