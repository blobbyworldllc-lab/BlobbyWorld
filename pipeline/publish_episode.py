"""
Stage 7 — YouTube Publishing & Telegram Approval Engine
(pipeline/publish_episode.py)

Safely publishes packaged Blobby World episodes and shorts to YouTube:
1. Telegram approval gate: requires approval from TELEGRAM_CHAT_ID before publishing (unless --approved).
2. YouTube Video Upload:
   - selfDeclaredMadeForKids: True
   - containsSyntheticMedia: True (Synthetic AI media declaration)
   - Category 27 (Education)
3. Thumbnail upload with graceful error recovery (does not crash if channel is unverified for custom thumbs).
4. Playlist loop: automatically adds episode to 'Blobby World Songs & Freeze Dances for Kids'.
5. Multi-Shorts release: publishes/schedules 3 vertical Shorts spaced daily.
6. Step-wise idempotency & crash recovery: tracks progress in publish_state.json so retries resume cleanly.
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
REPO_ROOT = BASE.parent
EPISODES = BASE / "episodes"

# Load environment overrides
ENV_PATH = REPO_ROOT / "blobby_pipeline" / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)
else:
    load_dotenv(override=True)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8776642470")
PLAYLIST_NAME = "Blobby World Songs & Freeze Dances for Kids"


class PublishError(Exception):
    pass


def load_publish_state(ep_dir: Path, episode: str) -> dict:
    """Loads existing publish state or initializes fresh tracking state."""
    state_file = ep_dir / "publish_state.json"
    if state_file.exists():
        try:
            return json.loads(state_file.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {
        "episode_id": episode,
        "approval_status": "pending",
        "steps_completed": [],
        "youtube_video_id": None,
        "youtube_video_url": None,
        "thumbnail_uploaded": False,
        "playlist_added": False,
        "shorts_published": []
    }


def save_publish_state(ep_dir: Path, state: dict) -> None:
    """Persists publish state for crash recovery."""
    state_file = ep_dir / "publish_state.json"
    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def get_youtube_client():
    """Initializes authenticated YouTube API client."""
    from googleapiclient.discovery import build
    from google.oauth2.credentials import Credentials

    token_candidates = [
        REPO_ROOT / "blobby_pipeline" / "token.json",
        BASE / "token.json",
        Path("token.json")
    ]
    token_path = None
    for cand in token_candidates:
        if cand.exists():
            token_path = cand
            break

    if not token_path or not token_path.exists():
        raise PublishError(
            f"YouTube OAuth credentials 'token.json' not found. "
            f"Run python blobby_pipeline/auth_youtube.py to authenticate."
        )

    creds = Credentials.from_authorized_user_file(str(token_path), [
        'https://www.googleapis.com/auth/youtube.upload',
        'https://www.googleapis.com/auth/youtube'
    ])
    return build('youtube', 'v3', credentials=creds)


def request_telegram_approval(episode: str, package: dict) -> None:
    """Sends preview draft and approval keyboard to Telegram bot."""
    if not BOT_TOKEN:
        print("[!] TELEGRAM_BOT_TOKEN missing; skipping Telegram approval message.")
        return

    import asyncio
    from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
    from telegram.request import HTTPXRequest

    keyboard = [
        [
            InlineKeyboardButton("🚀 GO - Publish", callback_data=f"publish_{episode}"),
            InlineKeyboardButton("🗑️ Discard", callback_data=f"discard_{episode}")
        ]
    ]

    async def _send():
        req = HTTPXRequest(read_timeout=60, write_timeout=60)
        bot = Bot(token=BOT_TOKEN, request=req)
        caption = (
            f"🎬 <b>New Episode Package Ready: {episode.upper()}</b>\n\n"
            f"📌 <b>Title:</b> {package.get('title', 'Blobby World Episode')}\n"
            f"✨ <b>Chapters:</b> {len(package.get('chapters', []))} indexed\n"
            f"📱 <b>Shorts:</b> {len(package.get('shorts', []))} ready\n\n"
            f"Tap <b>🚀 GO - Publish</b> below to release on YouTube!"
        )
        thumb_path = Path(package.get("thumbnail_file", ""))
        if thumb_path.exists():
            with open(thumb_path, "rb") as tf:
                await bot.send_photo(
                    chat_id=CHAT_ID,
                    photo=tf,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
        else:
            await bot.send_message(
                chat_id=CHAT_ID,
                text=caption,
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )

    try:
        asyncio.run(_send())
        print(f"[*] Telegram approval request dispatched for {episode}.")
    except Exception as e:
        print(f"[!] Telegram notification notice: {e}")


def upload_video_to_youtube(
    youtube,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    is_short: bool = False,
    publish_at: str | None = None
) -> str:
    """
    Uploads video file to YouTube with:
    - selfDeclaredMadeForKids: True
    - containsSyntheticMedia: True
    - categoryId: 27
    """
    from googleapiclient.http import MediaFileUpload

    body = {
        'snippet': {
            'title': title,
            'description': description,
            'tags': tags,
            'categoryId': '27'  # Education
        },
        'status': {
            'privacyStatus': 'private' if publish_at else 'public',
            'selfDeclaredMadeForKids': True,
            'containsSyntheticMedia': True
        }
    }
    if publish_at:
        body['status']['publishAt'] = publish_at

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
    request = youtube.videos().insert(
        part=','.join(body.keys()),
        body=body,
        media_body=media
    )
    response = request.execute()
    return response['id']


def set_custom_thumbnail(youtube, video_id: str, thumb_path: Path) -> bool:
    """Sets custom video thumbnail with graceful error tolerance for unverified channels."""
    from googleapiclient.http import MediaFileUpload
    try:
        print(f"[*] Uploading custom thumbnail: {thumb_path}")
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(thumb_path))
        ).execute()
        print("[*] Custom thumbnail set successfully!")
        return True
    except Exception as e:
        # Non-fatal: unverified YouTube channels cannot upload custom thumbnails
        print(f"[!] Custom thumbnail notice: {e}. Video published successfully without custom thumbnail.")
        return False


def add_video_to_playlist(youtube, video_id: str, playlist_name: str = PLAYLIST_NAME) -> bool:
    """Finds or creates channel playlist and inserts video."""
    try:
        # Find playlist by title
        pl_req = youtube.playlists().list(part="snippet", mine=True, maxResults=50)
        pl_resp = pl_req.execute()
        target_pl_id = None
        for item in pl_resp.get("items", []):
            if item["snippet"]["title"].lower() == playlist_name.lower():
                target_pl_id = item["id"]
                break

        if not target_pl_id:
            # Create playlist
            new_pl = youtube.playlists().insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": playlist_name,
                        "description": "Continuous loop of official Blobby World nursery songs, preschool adventures, and freeze dances!"
                    },
                    "status": {"privacyStatus": "public"}
                }
            ).execute()
            target_pl_id = new_pl["id"]

        # Insert video into playlist
        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": target_pl_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id}
                }
            }
        ).execute()
        print(f"[*] Added video {video_id} to playlist '{playlist_name}'")
        return True
    except Exception as e:
        print(f"[!] Playlist update notice: {e}")
        return False


def send_published_alert(episode: str, video_title: str, video_url: str, shorts_count: int) -> None:
    """Notifies Telegram of completed live release."""
    try:
        from telegram_notify import send_blobby_notification
        send_blobby_notification(
            f"🎉 <b>Episode Live on YouTube!</b>\n\n"
            f"📌 <b>Title:</b> {video_title}\n"
            f"🔗 <b>Watch:</b> {video_url}\n"
            f"📱 <b>Shorts:</b> {shorts_count} scheduled\n\n"
            f"✨ <i>Blobby World Pipeline</i>"
        )
    except Exception as e:
        print(f"[!] Live notification notice: {e}")


def publish_episode(
    episode: str,
    approved: bool = False,
    youtube_client=None,
    package_path: Path | None = None
) -> dict:
    """
    Main orchestration entry point for publishing an episode:
    - Verifies approval state
    - Uploads main video
    - Sets thumbnail (error tolerant)
    - Adds to playlist
    - Schedules Shorts
    - Tracks all steps in publish_state.json for crash recovery
    """
    ep_dir = EPISODES / episode
    ep_dir.mkdir(parents=True, exist_ok=True)

    pkg_file = package_path or (ep_dir / "upload_package.json")
    if not pkg_file.exists():
        raise PublishError(f"Upload package not found at {pkg_file}. Run package_episode.py first.")

    package = json.loads(pkg_file.read_text(encoding="utf-8-sig"))
    state = load_publish_state(ep_dir, episode)

    # 1. Approval Gate
    if approved:
        state["approval_status"] = "approved"
        if "approval" not in state["steps_completed"]:
            state["steps_completed"].append("approval")
        save_publish_state(ep_dir, state)

    if state.get("approval_status") != "approved":
        request_telegram_approval(episode, package)
        save_publish_state(ep_dir, state)
        print(f"[*] Episode {episode} is waiting for Telegram approval. Tap '🚀 GO - Publish' in bot.")
        return {"status": "waiting_for_approval", "episode": episode}

    # 2. Authenticate YouTube
    youtube = youtube_client
    if youtube is None:
        youtube = get_youtube_client()

    # 3. Upload Main Video
    if "upload_main" not in state["steps_completed"]:
        video_path = Path(package["video_file"])
        if not video_path.exists():
            raise PublishError(f"Master video file does not exist: {video_path}")

        print(f"[*] Uploading main episode video: {video_path}")
        video_id = upload_video_to_youtube(
            youtube=youtube,
            video_path=video_path,
            title=package["title"],
            description=package["description"],
            tags=package["tags"],
            is_short=False
        )
        state["youtube_video_id"] = video_id
        state["youtube_video_url"] = f"https://youtu.be/{video_id}"
        state["steps_completed"].append("upload_main")
        save_publish_state(ep_dir, state)
    else:
        video_id = state["youtube_video_id"]
        print(f"[*] Main video already uploaded: {state.get('youtube_video_url')}")

    # 4. Set Custom Thumbnail (graceful failure)
    if "set_thumbnail" not in state["steps_completed"]:
        thumb_path = Path(package.get("thumbnail_file", ""))
        if thumb_path.exists():
            success = set_custom_thumbnail(youtube, video_id, thumb_path)
            state["thumbnail_uploaded"] = success
        state["steps_completed"].append("set_thumbnail")
        save_publish_state(ep_dir, state)

    # 5. Add to Playlist
    if "add_to_playlist" not in state["steps_completed"]:
        success = add_video_to_playlist(youtube, video_id, PLAYLIST_NAME)
        state["playlist_added"] = success
        state["steps_completed"].append("add_to_playlist")
        save_publish_state(ep_dir, state)

    # 6. Publish Shorts
    shorts = package.get("shorts", [])
    now = datetime.datetime.now(datetime.timezone.utc)
    for idx, sh in enumerate(shorts):
        step_name = f"publish_short_{sh.get('short_id', idx + 1)}"
        if step_name not in state["steps_completed"]:
            short_file = Path(sh["file_path"])
            if short_file.exists():
                print(f"[*] Uploading Short {idx + 1}: {sh['title']}")
                # Schedule daily release (Day 1, Day 2, Day 3)
                publish_time = now + datetime.timedelta(days=idx + 1)
                iso_time = publish_time.strftime("%Y-%m-%dT15:00:00Z")
                try:
                    s_id = upload_video_to_youtube(
                        youtube=youtube,
                        video_path=short_file,
                        title=sh["title"],
                        description=sh["description"],
                        tags=sh["tags"],
                        is_short=True,
                        publish_at=iso_time
                    )
                    state["shorts_published"].append({"short_id": sh.get("short_id", idx + 1), "video_id": s_id})
                except Exception as se:
                    print(f"[!] Short upload notice: {se}")
            state["steps_completed"].append(step_name)
            save_publish_state(ep_dir, state)

    # 7. Notify Telegram
    if "telegram_notify" not in state["steps_completed"]:
        send_published_alert(
            episode=episode,
            video_title=package["title"],
            video_url=state.get("youtube_video_url", f"https://youtu.be/{video_id}"),
            shorts_count=len(state["shorts_published"])
        )
        state["steps_completed"].append("telegram_notify")
        save_publish_state(ep_dir, state)

    print(f"[*] Publish workflow complete for {episode}!")
    print(f"    URL: {state.get('youtube_video_url')}")
    return state


def main():
    parser = argparse.ArgumentParser(description="Publish Blobby World Episode to YouTube")
    parser.add_argument("--episode", required=True, help="Episode identifier, e.g. ep001")
    parser.add_argument("--approved", action="store_true", help="Bypass Telegram approval wait")
    parser.add_argument("--package", help="Optional path to upload_package.json")
    args = parser.parse_args()

    publish_episode(
        episode=args.episode,
        approved=args.approved,
        package_path=Path(args.package) if args.package else None
    )


if __name__ == "__main__":
    main()
