import os
import sys
from pathlib import Path
import requests

BOT_TOKEN = "8678330941:AAG8gzg0Niek1RoBdHOuYUL9YRGo7uv4VgA"
CHAT_ID = "8776642470"

def send_preview(audio_path, caption):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendAudio"
    p = Path(audio_path)
    if not p.exists():
        print(f"File not found: {p}")
        return
    with open(p, "rb") as f:
        files = {"audio": (p.name, f, "audio/mpeg")}
        data = {"chat_id": CHAT_ID, "caption": caption}
        resp = requests.post(url, data=data, files=files, timeout=60)
        print("Telegram Response:", resp.json())

if __name__ == "__main__":
    audio_f = "pipeline/episodes/ep004/version_A_synthetic_tts_mix.mp3"
    send_preview(audio_f, "🚒 Episode 4 Song - Version A (100% Synthetic BGM + Neural Dialogue Vocals)")
