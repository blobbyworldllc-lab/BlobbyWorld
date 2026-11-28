import json
import subprocess
from pathlib import Path

from paths import OUTPUT

video_path = OUTPUT / "Episode 6" / "BlobbyWorld_Episode6_DisneyMaster_1080p.mp4"
out_dir = OUTPUT / "Episode 6"

# 1. Extract 3 high-impact thumbnail candidates
timestamps = {
    "thumbnail_starting_grid.jpg": "00:01:22.500",
    "thumbnail_bubble_trap.jpg": "00:01:42.000",
    "thumbnail_finish_confetti.jpg": "00:02:12.500"
}

for name, ts in timestamps.items():
    dest = out_dir / name
    cmd = [
        "ffmpeg", "-y",
        "-ss", ts,
        "-i", str(video_path),
        "-vframes", "1",
        "-q:v", "2",
        str(dest)
    ]
    subprocess.run(cmd, capture_output=True)
    print(f"Extracted {name} at {ts} ({dest.exists()})")

# Copy primary thumbnail to thumbnail.jpg
import shutil
shutil.copyfile(out_dir / "thumbnail_starting_grid.jpg", out_dir / "thumbnail.jpg")
print("Set thumbnail_starting_grid.jpg as default thumbnail.jpg")

# 2. Create YouTube Upload Package JSON
pkg = {
    "title": "The Grand Speedway Race! 🏁 Roomba Race Car Song + Dragon Stunts | Blobby World Ep 6",
    "description": (
        "Vroom vroom! Join Mom, Viv, Turbo 54, Bolt 45, and baby dragons Astrid & Flamewelp "
        "as they enter the Grand Speedway Race! When mischievous Grumplesnort tries a tricky scheme, "
        "can teamwork, fair play, and a giant friendly bubble save the day? 🏎️💨🎈\n\n"
        "🎵 Sing along with Blobby World's all-new original musical episode!\n\n"
        "⏱️ CHAPTER TIMESTAMPS:\n"
        "0:00 - Blobby World Theme & Wake-Up Call\n"
        "0:24 - Flamewelp's Toasty Marshmallow Surprise (Bleh!)\n"
        "0:39 - Roombas Slalom & Convertible Practice\n"
        "0:53 - Mud Puddle Splash & Soapy Carwash Clean-Up\n"
        "1:11 - Grumplesnort's Secret Race Strategy\n"
        "1:22 - 3, 2, 1... BLAST OFF! The Grand Speedway Pack Surge\n"
        "1:30 - Straightaway 3-Way Battle & Hay Bale Dodge\n"
        "1:35 - Villain Sabotage Comical Fizzle\n"
        "1:40 - Astrid's Giant Bubble Trap & Haystack Drop\n"
        "1:56 - Haystack Rescue & The Fair Play Lesson\n"
        "2:07 - Checkered Flag Photo-Finish Victory!\n"
        "2:17 - 'We All Win' Joyous Celebration & Sunset Drive Home\n\n"
        "🌟 Don't forget to LIKE & SUBSCRIBE for more weekly musical adventures!\n\n"
        "#BlobbyWorld #KidsSongs #GrandSpeedway #ToddlerLearning #FreezeDance #CartoonCars #EducationalVideos #KidsMusic #PreschoolFun"
    ),
    "tags": [
        "blobby world",
        "kids songs",
        "grand speedway race",
        "roomba race car",
        "car race song",
        "cartoon cars for kids",
        "dragon cartoon",
        "freeze dance",
        "educational kids videos",
        "toddler songs",
        "disney musical kids",
        "cocomelon style",
        "super simple songs",
        "preschool music",
        "nursery rhymes 2026",
        "flamewelp",
        "astrid",
        "zoombot",
        "fair play song for kids"
    ],
    "categoryId": "27",
    "privacyStatus": "private",  # owner's rule: uploads private, see pipeline/upload_policy.py
    "selfDeclaredMadeForKids": True
}

pkg_path = out_dir / "upload_package.json"
with open(pkg_path, "w", encoding="utf-8") as f:
    json.dump(pkg, f, indent=2, ensure_ascii=False)

print(f"Created YouTube upload package at {pkg_path}")
