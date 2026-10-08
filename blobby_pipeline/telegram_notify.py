"""
Helper utility to dispatch notifications to the official Blobby World Telegram bot (@blobby_world_bot).
Ensures local .env overrides any machine-level tokens.
"""

import os
from pathlib import Path
import requests
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)
else:
    load_dotenv(override=True)

BLOBBY_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BLOBBY_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8776642470")

def send_blobby_notification(text: str, reply_markup=None):
    if not BLOBBY_TOKEN:
        print("[!] Blobby Telegram bot token not configured.")
        return False
    payload = {
        "chat_id": BLOBBY_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        res = requests.post(
            f"https://api.telegram.org/bot{BLOBBY_TOKEN}/sendMessage",
            json=payload,
            timeout=15
        )
        data = res.json()
        if data.get("ok"):
            print("[OK] Notification sent to @blobby_world_bot")
            return True
        else:
            print(f"[!] Telegram API error: {data}")
            return False
    except Exception as e:
        print(f"[!] Failed to send Telegram notification: {e}")
        return False
