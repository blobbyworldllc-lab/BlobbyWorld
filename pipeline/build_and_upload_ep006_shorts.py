"""
build_and_upload_ep006_shorts.py
Extract and publish the 3 High-Retention Vertical Shorts for Episode 6 (1M+ View Engine).
"""

import sys
import time
import subprocess
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

from paths import ROOT as BASE  # noqa: E402
EP6_FINAL = BASE / "output" / "Episode 6" / "BlobbyWorld_Episode6_DisneyMaster_1080p.mp4"
HOOK = BASE / "blobby_pipeline" / "assets" / "intro_snappy_hook.mp4"
TOKEN_FILE = BASE / "blobby_pipeline" / "token.json"
SHORTS_OUT = BASE / "pipeline" / "shorts"
SHORTS_OUT.mkdir(parents=True, exist_ok=True)

EP6_URL = "https://youtu.be/R9zIf2NyD1U"
FONT_PATH = "C\\:/Windows/Fonts/arialbd.ttf"

EP6_SHORTS = [
    {
        "out_name": "short_ep6_race_blastoff.mp4",
        "start_s": 81.5,
        "dur_s": 18.0,
        "context_banner": "3, 2, 1... BLAST OFF!",
        "sub_text": "VROOM! WATCH THEM GO!",
        "title": "3, 2, 1... BLAST OFF! 🏎️💨 Robot Race Surge #Shorts",
        "description": (
            "Green lights flash and the race roars to life! 🏎️💨 "
            "Watch Turbo 54 and Bolt 45 surge into the lead with dozens of colorful competitor roombas!\n\n"
            f"🎬 Watch the full episode: {EP6_URL}\n\n"
            "#BlobbyWorld #RaceCarSong #ActionSongs #KidsSongs #3DAnimation #Shorts #ToddlerFun #CarsForKids"
        ),
        "tags": ["BlobbyWorld", "RaceCarSong", "ActionSongs", "KidsSongs", "Shorts", "3DAnimation", "ToddlerSongs", "ReadySetGo", "CarsForKids"]
    },
    {
        "out_name": "short_ep6_bubble_trap.mp4",
        "start_s": 100.0,
        "dur_s": 18.5,
        "context_banner": "GIANT BUBBLE TRAP!",
        "sub_text": "POP! DROP INTO THE HAY!",
        "title": "Giant Bubble Trap! 🫧🛑 Flying Dragon Stunt #Shorts",
        "description": (
            "Astrid swoops in and blows a GIANT iridescent bubble to stop the tricky scheme! "
            "Watch the bubble float over the speedway and pop into the haystack with a hilarious sneeze! 🫧😂\n\n"
            f"🎬 Watch the full episode: {EP6_URL}\n\n"
            "#BlobbyWorld #DragonCartoon #KidsSongs #Shorts #BubbleDance #ToddlerHumor #CartoonsForKids #FunnyMoments"
        ),
        "tags": ["BlobbyWorld", "DragonCartoon", "KidsSongs", "Shorts", "BubbleDance", "ToddlerHumor", "BabyDragons", "FreezeDance"]
    },
    {
        "out_name": "short_ep6_marshmallow_bleh.mp4",
        "start_s": 22.0,
        "dur_s": 17.5,
        "context_banner": "OOPS! TOASTY MARSHMALLOW!",
        "sub_text": "BLEH! TOO CRUNCHY!",
        "title": "Dragon Toast Fire Gag! 🔥🤣 Viv's Marshmallow Shock #Shorts",
        "description": (
            "Flamewelp tries to help toast Viv's fluffy marshmallow... WHOOSH! 🔥 "
            "Oops, it turned pitch black! Viv takes one bite and says BLEH! 🤣\n\n"
            f"🎬 Watch the full episode: {EP6_URL}\n\n"
            "#BlobbyWorld #FunnyKids #KidsSongs #Shorts #3DAnimation #Cartoon #Bleh #ToddlerComedy"
        ),
        "tags": ["BlobbyWorld", "FunnyKids", "KidsSongs", "Shorts", "3DAnimation", "Cartoon", "MarshmallowGag", "ToddlerComedy"]
    }
]

def ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)

def render_short(cfg):
    out_name = cfg["out_name"]
    start_s = cfg["start_s"]
    dur_s = cfg["dur_s"]
    context_banner = cfg["context_banner"]
    sub_text = cfg["sub_text"]

    print(f"\n[*] Rendering 9:16 Short: {cfg['title']} ({out_name})...", flush=True)
    raw_cut = SHORTS_OUT / f"raw_{out_name}"
    final_out = SHORTS_OUT / out_name

    fade_out_st = max(0.0, dur_s - 0.6)

    # 9:16 Hybrid Blurred Backdrop (Preserves full 16:9 action centered, zero cropping of Roombas or dragons)
    filter_complex = (
        "[0:v]scale=1080:608:flags=lanczos[fg];"
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
        "[bg][fg]overlay=0:(1920-608)/2[v];"
        f"[v]drawtext=fontfile='{FONT_PATH}':text='{context_banner}':fontcolor=0xFFD700:fontsize=72:borderw=6:bordercolor=black:"
        f"x=(w-text_w)/2:y=450:enable='between(t,0,2.5)',"
        f"drawtext=fontfile='{FONT_PATH}':text='{sub_text}':fontcolor=0x00FFFF:fontsize=64:borderw=5:bordercolor=black:"
        f"x=(w-text_w)/2:y=1420:enable='gte(t,2.5)',"
        f"fade=t=out:st={fade_out_st:.2f}:d=0.6[vout]"
    )

    af = f"afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out_st:.2f}:d=0.6"

    ff([
        "-ss", str(start_s), "-i", str(EP6_FINAL),
        "-t", str(dur_s),
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "0:a:0",
        "-af", af,
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "320k",
        str(raw_cut)
    ])

    # Concat with 1.2s Snappy Brand Hook
    if HOOK.exists():
        filter_complex_concat = (
            "[0:v]settb=AVTB,setpts=PTS-STARTPTS[v0];"
            "[1:v]settb=AVTB,setpts=PTS-STARTPTS[v1];"
            "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
            "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
            "[v0][v1]concat=n=2:v=1:a=0[v];"
            "[a0][a1]acrossfade=d=0.25:c1=tri:c2=tri[a]"
        )
        ff([
            "-i", str(HOOK),
            "-i", str(raw_cut),
            "-filter_complex", filter_complex_concat,
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast",
            "-c:a", "aac", "-b:a", "320k",
            str(final_out)
        ])
        if raw_cut.exists():
            raw_cut.unlink()
    else:
        raw_cut.rename(final_out)

    print(f"[OK] Rendered Short: {final_out} ({final_out.stat().st_size / (1024*1024):.2f} MB)", flush=True)
    return final_out

def upload_shorts():
    if not TOKEN_FILE.exists():
        print(f"[!] Error: {TOKEN_FILE} not found!")
        return

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    youtube = build("youtube", "v3", credentials=creds)

    uploaded = []
    for cfg in EP6_SHORTS:
        # 1. Render Short
        video_path = render_short(cfg)

        # 2. Upload to YouTube
        print(f"[*] Uploading to YouTube: {cfg['title']}...", flush=True)
        body = {
            "snippet": {
                "title": cfg["title"],
                "description": cfg["description"],
                "tags": cfg["tags"],
                "categoryId": "27"
            },
            "status": {
                "privacyStatus": "private",  # owner's rule: uploads private, see pipeline/upload_policy.py
                "selfDeclaredMadeForKids": True
            }
        }
        media = MediaFileUpload(str(video_path), chunksize=5*1024*1024, resumable=True)
        req = youtube.videos().insert(part=",".join(body.keys()), body=body, media_body=media)
        res = req.execute()
        v_id = res["id"]
        short_url = f"https://youtube.com/shorts/{v_id}"
        print(f"[+] SUCCESS! Published Short: {short_url}\n", flush=True)
        uploaded.append((cfg["title"], short_url))
        time.sleep(3)

    # 3. Dispatch Telegram Summary
    print("\n=== ALL EPISODE 6 SHORTS PUBLISHED ===")
    lines = ["📱 <b>New Episode 6 Promotional Shorts Published to YouTube!</b>\n"]
    for title, url in uploaded:
        print(f"- {title}: {url}")
        lines.append(f"• <a href='{url}'>{title}</a>")
    lines.append(f"\n🎬 <i>Full Episode 6:</i> {EP6_URL}")

    try:
        sys.path.insert(0, str(BASE / "blobby_pipeline"))
        from telegram_notify import send_blobby_notification
        send_blobby_notification("\n".join(lines))
        print("[+] Dispatched live Telegram notification to @blobby_world_bot!")
    except Exception as e:
        print(f"[!] Telegram alert notice: {e}")

if __name__ == "__main__":
    upload_shorts()
